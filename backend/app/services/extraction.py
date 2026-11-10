"""Read a linked document with a language model and compare it with the contract.

Flow (SPEC.md "Upload und KI-Auslesen"): Paperless text → model (Ollama first,
Claude API as fallback when Ollama fails or the answer is thin or unsure) →
suggestion per field, stored in `extraction` → the user picks the fields to take
over → `apply` writes them with origin "document_confirmed".
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.domain import extraction as ex
from app.domain.custom_fields import FieldDefinition, clean
from app.integrations.llm import ClaudeExtractor, Extractor, ModelError, OllamaExtractor
from app.integrations.paperless import PaperlessClient, PaperlessError
from app.models import Contract, ContractType, Document, Extraction, PricePeriod, Provider, User
from app.models.contracts import ExtractionStatus, PriceKind
from app.services import contracts as svc

log = logging.getLogger(__name__)

SOURCE = "document_confirmed"
_FIXED = (PriceKind.PREMIUM, PriceKind.INSTALLMENT, PriceKind.BASE_PRICE)

# Contract columns the model may suggest (besides provider, price, custom fields).
_COLUMNS = {
    "contract_number",
    "customer_number",
    "contract_date",
    "start_date",
    "min_term_months",
    "renewal_months",
    "notice_amount",
    "notice_unit",
    "payment_frequency_months",
    "payment_method",
    "mandate_reference",
}


def extractors_from_settings(settings: Settings | None = None) -> list[Extractor]:
    """Models in the order they are tried."""
    s = settings or get_settings()
    ollama = (
        OllamaExtractor(s.ollama_url, s.ollama_model, s.ollama_num_ctx, s.ollama_text_budget)
        if s.ollama_url
        else None
    )
    claude = ClaudeExtractor(s.anthropic_api_key, s.claude_model) if s.anthropic_api_key else None
    order = {"ollama": [ollama], "claude": [claude], "auto": [ollama, claude]}
    return [e for e in order.get(s.extraction_mode, [ollama, claude]) if e is not None]


def _fixed_price(contract: Contract, today: date) -> PricePeriod | None:
    prices = [p for p in svc.current_prices(contract.prices, today) if p.kind in _FIXED]
    return prices[0] if prices else None


def current_values(db: Session, contract: Contract, today: date) -> dict[str, object]:
    values: dict[str, object] = {key: getattr(contract, key) for key in _COLUMNS}
    if contract.min_term_months == 0:
        values["min_term_months"] = None  # 0 is the form default, not a known value
    for key in ("contract_date", "start_date"):
        if values[key] is not None:
            values[key] = values[key].isoformat()
    for key in ("notice_unit",):
        if values[key] is not None:
            values[key] = str(values[key])
    provider = db.get(Provider, contract.provider_id) if contract.provider_id else None
    values["provider_name"] = provider.name if provider else None
    price = _fixed_price(contract, today)
    values["price_amount"] = str(price.amount.quantize(Decimal("0.01"))) if price else None
    for key, value in (contract.custom_fields or {}).items():
        values[ex.CUSTOM_PREFIX + key] = value
    return values


def _targets(db: Session, contract: Contract) -> tuple[list[ex.Target], ContractType | None]:
    contract_type = (
        db.get(ContractType, contract.contract_type_id) if contract.contract_type_id else None
    )
    return ex.targets_for(contract_type.field_definitions if contract_type else []), contract_type


def _weight(suggestions: list[ex.Suggestion]) -> float:
    return sum(s.confidence for s in suggestions if s.value is not None)


def start(db: Session, user: User, document: Document) -> Extraction:
    extraction = Extraction(
        document_id=document.id,
        status=ExtractionStatus.RUNNING,
        started_by_id=user.id,
        model="",
        prompt_version=ex.PROMPT_VERSION,
        raw_response="",
        suggested_fields={},
    )
    db.add(extraction)
    db.flush()
    return extraction


def run(
    db: Session,
    extraction_id: uuid.UUID,
    paperless: PaperlessClient,
    extractors: list[Extractor],
    threshold: float = 0.6,
) -> Extraction:
    """Read the document; never raises, failures end up in `extraction.error`."""
    extraction = db.get(Extraction, extraction_id)
    document = db.get(Document, extraction.document_id)
    contract = db.get(Contract, document.contract_id)
    try:
        if not extractors:
            raise ModelError("Kein Sprachmodell angebunden")
        if document.paperless_id is None:
            raise ModelError("Dokument ist in Paperless noch nicht verarbeitet")
        text = paperless.content(document.paperless_id)
        if len(text.strip()) < 50:
            raise ModelError("Paperless hat zu diesem Dokument keinen Text erkannt")
        targets, contract_type = _targets(db, contract)
        schema = ex.response_schema(targets)
        best: tuple[list[ex.Suggestion], object] | None = None
        errors = []
        for extractor in extractors:
            prompt = ex.build_prompt(
                targets,
                ex.select_text(text, extractor.text_budget),
                contract_type.name if contract_type else None,
            )
            try:
                answer = extractor.extract(ex.SYSTEM_PROMPT, prompt, schema)
            except ModelError as exc:
                log.warning("extraction %s: %s", extraction_id, exc)
                errors.append(str(exc))
                continue
            suggestions = ex.parse_response(targets, answer.data, text)
            # More fields found with confidence beats a few sure ones.
            if best is None or _weight(suggestions) > _weight(best[0]):
                best = (suggestions, answer)
            if not ex.needs_fallback(suggestions, threshold):
                break
        if best is None:
            raise ModelError("; ".join(errors) or "Kein Ergebnis")
        suggestions, answer = best
        extraction.model = answer.model
        extraction.raw_response = answer.raw
        extraction.suggested_fields = {s.key: s.to_json() for s in suggestions}
        confidence = ex.overall_confidence(suggestions)
        extraction.confidence = (
            Decimal(str(round(confidence, 3))) if confidence is not None else None
        )
        extraction.status = ExtractionStatus.DONE
        document.read_by_ai = True
    except (ModelError, PaperlessError) as exc:
        extraction.status = ExtractionStatus.FAILED
        extraction.error = str(exc)
    except Exception as exc:  # pragma: no cover - keep the request from hanging in "running"
        log.exception("extraction %s failed", extraction_id)
        extraction.status = ExtractionStatus.FAILED
        extraction.error = f"Unerwarteter Fehler: {exc.__class__.__name__}"
    db.commit()
    return extraction


def diffs(
    db: Session, extraction: Extraction, contract: Contract, today: date
) -> list[ex.FieldDiff]:
    targets, _ = _targets(db, contract)
    suggestions = []
    for target in targets:
        stored = (extraction.suggested_fields or {}).get(target.key) or {}
        suggestions.append(
            ex.Suggestion(
                key=target.key,
                label=target.label,
                value=stored.get("value"),
                raw_value=stored.get("raw_value"),
                source_text=stored.get("source_text"),
                confidence=float(stored.get("confidence") or 0),
                verified=bool(stored.get("verified")),
                note=stored.get("note"),
            )
        )
    return ex.compare(targets, suggestions, current_values(db, contract, today))


class ApplyError(ValueError):
    pass


def apply(
    db: Session,
    user: User,
    extraction: Extraction,
    contract: Contract,
    keys: list[str],
    today: date,
    price_valid_from: date | None = None,
) -> list[str]:
    """Take over the chosen fields; returns the keys actually changed."""
    by_key = {d.key: d for d in diffs(db, extraction, contract, today)}
    unknown = [k for k in keys if k not in by_key]
    if unknown:
        raise ApplyError(f"Unbekannte Felder: {', '.join(unknown)}")
    before = svc.snapshot(contract)
    sources = dict(contract.field_sources or {})
    custom = dict(contract.custom_fields or {})
    custom_changed = False
    changed: list[str] = []
    suggested = {
        k: by_key[k].suggestion.value for k in keys if by_key[k].suggestion.value is not None
    }

    for key, value in suggested.items():
        if by_key[key].status == ex.DiffStatus.SAME:
            sources[key] = SOURCE
            continue
        if key in _COLUMNS:
            if key in ("contract_date", "start_date"):
                value = date.fromisoformat(str(value))
            elif key in (
                "min_term_months",
                "renewal_months",
                "notice_amount",
                "payment_frequency_months",
            ):
                value = int(float(value))
            setattr(contract, key, value)
        elif key == "provider_name":
            name = str(value).strip()
            provider = db.scalar(
                select(Provider).where(
                    Provider.household_id == contract.household_id, Provider.name.ilike(name)
                )
            )
            if provider is None:
                provider = Provider(household_id=contract.household_id, name=name)
                db.add(provider)
                db.flush()
            contract.provider_id = provider.id
        elif key == "price_amount":
            current = _fixed_price(contract, today)
            interval = suggested.get("payment_frequency_months") or (
                current.interval_months if current else contract.payment_frequency_months or 1
            )
            amount = Decimal(str(value))
            valid_from = price_valid_from or today
            kind = current.kind if current else PriceKind.PREMIUM
            same_day = next(
                (p for p in contract.prices if p.kind == kind and p.valid_from == valid_from), None
            )
            if same_day is not None:  # correct that day's price instead of adding a second one
                same_day.amount = amount
                same_day.interval_months = int(float(interval))
            else:
                contract.prices.append(
                    PricePeriod(
                        valid_from=valid_from,
                        amount=amount,
                        interval_months=int(float(interval)),
                        kind=kind,
                    )
                )
            svc.audit(
                db,
                user.household_id,
                user.id,
                "contract",
                contract.id,
                {"price": f"{current.amount} ab {current.valid_from}" if current else None},
                {"price": f"{amount} ab {price_valid_from or today} (aus Dokument)"},
            )
        elif key.startswith(ex.CUSTOM_PREFIX):
            custom[key.removeprefix(ex.CUSTOM_PREFIX)] = value
            custom_changed = True
        sources[key] = SOURCE
        changed.append(key)

    if custom_changed:
        contract_type = db.get(ContractType, contract.contract_type_id)
        definitions = [
            FieldDefinition.from_json(d) for d in (contract_type.field_definitions or [])
        ]
        for d in definitions:
            if d.type.value == "bool" and custom.get(d.key) in ("ja", "nein"):
                custom[d.key] = custom[d.key] == "ja"
        try:
            contract.custom_fields = clean(definitions, custom)
        except ValueError as exc:
            raise ApplyError(str(exc)) from exc
    contract.field_sources = sources
    svc.sync_calculated_deadline(db, contract, today)
    svc.audit(
        db, user.household_id, user.id, "contract", contract.id, before, svc.snapshot(contract)
    )
    extraction.accepted_by_id = user.id
    extraction.accepted_at = datetime.now(UTC)
    return changed
