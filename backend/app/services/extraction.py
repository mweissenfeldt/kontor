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
from app.models import (
    Contract,
    ContractType,
    Document,
    Extraction,
    Person,
    PricePeriod,
    Provider,
    User,
)
from app.models.contracts import ExtractionStatus, PriceKind
from app.services import contracts as svc

log = logging.getLogger(__name__)

SOURCE = "document_confirmed"
HOLDER_KEY = "holder_person"
_FIXED = (PriceKind.PREMIUM, PriceKind.INSTALLMENT, PriceKind.BASE_PRICE)

# Contract columns the model may suggest (besides provider, price, custom fields).
COLUMNS = {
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
    "payment_due_date",
}
DATE_COLUMNS = ("contract_date", "start_date", "payment_due_date")
# Provider columns the model may suggest (Stammdaten, shared by all the provider's contracts).
PROVIDER_FIELDS = (
    "address",
    "cancellation_address",
    "email",
    "phone",
    "portal_url",
    "iban",
    "creditor_id",
)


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
    values: dict[str, object] = {key: getattr(contract, key) for key in COLUMNS}
    if contract.min_term_months == 0:
        values["min_term_months"] = None  # 0 is the form default, not a known value
    for key in DATE_COLUMNS:
        if values[key] is not None:
            values[key] = values[key].isoformat()
    for key in ("notice_unit",):
        if values[key] is not None:
            values[key] = str(values[key])
    provider = db.get(Provider, contract.provider_id) if contract.provider_id else None
    values["provider_name"] = provider.name if provider else None
    for field in PROVIDER_FIELDS:
        values[ex.PROVIDER_PREFIX + field] = getattr(provider, field) if provider else None
    price = _fixed_price(contract, today)
    values["price_amount"] = str(price.amount.quantize(Decimal("0.01"))) if price else None
    for key, value in (contract.custom_fields or {}).items():
        values[ex.CUSTOM_PREFIX + key] = value
    return values


def household_types(db: Session, household_id: uuid.UUID) -> dict[str, ContractType]:
    rows = db.scalars(
        select(ContractType)
        .where(ContractType.household_id == household_id)
        .order_by(ContractType.name)
    )
    return {t.name: t for t in rows}


def _type_targets(contract_type: ContractType | None) -> list[ex.Target]:
    return ex.targets_for(contract_type.field_definitions if contract_type else [])


def targets_for_extraction(
    db: Session, extraction: Extraction, document: Document, contract: Contract | None
) -> tuple[list[ex.Target], ContractType | None]:
    """Fields shown for an extraction: the contract's type, or for the intake the
    type the model chose (plus the type question itself)."""
    if contract is not None:
        ctype = (
            db.get(ContractType, contract.contract_type_id) if contract.contract_type_id else None
        )
        return _type_targets(ctype), ctype
    types = household_types(db, document.household_id)
    chosen = ((extraction.suggested_fields or {}).get(ex.TYPE_KEY) or {}).get("value")
    ctype = types.get(chosen) if chosen else None
    return [ex.classification_target(list(types)), *_type_targets(ctype)], ctype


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


def _ask(
    extractors: list[Extractor],
    targets: list[ex.Target],
    text: str,
    type_name: str | None,
    threshold: float,
) -> tuple[list[ex.Suggestion], str, str]:
    """Ask the models in order; returns suggestions, model name and raw answer."""
    schema = ex.response_schema(targets)
    best = None
    errors = []
    for extractor in extractors:
        prompt = ex.build_prompt(targets, ex.select_text(text, extractor.text_budget), type_name)
        try:
            answer = extractor.extract(ex.SYSTEM_PROMPT, prompt, schema)
        except ModelError as exc:
            log.warning("extraction: %s", exc)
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
    return best[0], best[1].model, best[1].raw


def _provider_pass(
    extractors: list[Extractor], text: str, type_name: str | None, threshold: float
) -> tuple[list[ex.Suggestion], str | None, str | None]:
    """Provider master data in a short pass of its own; a failure keeps the rest."""
    try:
        return _ask(extractors, list(ex.PROVIDER_TARGETS), text, type_name, threshold)
    except ModelError as exc:
        log.warning("extraction, provider pass: %s", exc)
        return [], None, None


def _fixed(key: str, label: str, value: str, note: str) -> ex.Suggestion:
    """A value Kontor knows without the model (given type, matched person)."""
    return ex.Suggestion(key, label, value, None, None, 1.0, True, note)


def run(
    db: Session,
    extraction_id: uuid.UUID,
    paperless: PaperlessClient,
    extractors: list[Extractor],
    threshold: float = 0.6,
    contract_type_id: uuid.UUID | None = None,
) -> Extraction:
    """Read the document; never raises, failures end up in `extraction.error`.

    With a contract, the fields of its type are read. Without one (intake), the
    model first reads the general fields and picks the contract type, then a
    second pass reads the type-specific fields; `contract_type_id` skips the
    choice. The holder is matched by name against the household's persons.
    """
    extraction = db.get(Extraction, extraction_id)
    document = db.get(Document, extraction.document_id)
    contract = db.get(Contract, document.contract_id) if document.contract_id else None
    try:
        if not extractors:
            raise ModelError("Kein Sprachmodell angebunden")
        if document.paperless_id is None:
            raise ModelError("Dokument ist in Paperless noch nicht verarbeitet")
        text = paperless.content(document.paperless_id)
        if len(text.strip()) < 50:
            raise ModelError("Paperless hat zu diesem Dokument keinen Text erkannt")
        models, raws = [], []
        if contract is not None:
            targets, ctype = targets_for_extraction(db, extraction, document, contract)
            suggestions, model, raw = _ask(
                extractors,
                [t for t in targets if not ex.is_provider(t)],
                text,
                ctype.name if ctype else None,
                threshold,
            )
            models.append(model)
            raws.append(raw)
        else:
            types = household_types(db, document.household_id)
            given = next((t for t in types.values() if t.id == contract_type_id), None)
            if given is not None:
                suggestions = [_fixed(ex.TYPE_KEY, "Vertragsart", given.name, "vorgegeben")]
                found, model, raw = _ask(
                    extractors,
                    [t for t in _type_targets(given) if not ex.is_provider(t)],
                    text,
                    given.name,
                    threshold,
                )
                suggestions += found
                models.append(model)
                raws.append(raw)
            else:
                first = [ex.classification_target(list(types)), *ex.BASE_TARGETS]
                suggestions, model, raw = _ask(extractors, first, text, None, threshold)
                models.append(model)
                raws.append(raw)
                ctype = ex.type_from(suggestions, types)
                extra = [
                    t
                    for t in (_type_targets(ctype) if ctype else [])
                    if t.key.startswith(ex.CUSTOM_PREFIX)
                ]
                if extra:
                    try:
                        found, model, raw = _ask(extractors, extra, text, ctype.name, threshold)
                        suggestions += found
                        models.append(model)
                        raws.append(raw)
                    except ModelError as exc:  # keep the first pass
                        log.warning("extraction %s, second pass: %s", extraction_id, exc)
            # Type dates come from the second pass; check them against the first pass's dates.
            chosen_type = given or ex.type_from(suggestions, types)
            suggestions = ex.check_dates(_type_targets(chosen_type), suggestions)
            ctype = chosen_type
            persons = db.scalars(select(Person).where(Person.household_id == document.household_id))
            name = ex.match_person(text, [p.name for p in persons])
            if name:
                suggestions.append(_fixed(HOLDER_KEY, "Vertragsnehmer", name, "Name im Dokument"))
        found, model, raw = _provider_pass(
            extractors, text, ctype.name if ctype else None, threshold
        )
        suggestions += found
        if model:
            models.append(model)
            raws.append(raw)
        extraction.model = " + ".join(dict.fromkeys(models))[:100]
        extraction.raw_response = "\n---\n".join(raws)
        extraction.suggested_fields = {s.key: s.to_json() for s in suggestions}
        model_suggestions = [s for s in suggestions if s.key not in (ex.TYPE_KEY, HOLDER_KEY)]
        confidence = ex.overall_confidence(model_suggestions)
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


def stored_suggestion(extraction: Extraction, key: str, label: str) -> ex.Suggestion:
    stored = (extraction.suggested_fields or {}).get(key) or {}
    return ex.Suggestion(
        key=key,
        label=label,
        value=stored.get("value"),
        raw_value=stored.get("raw_value"),
        source_text=stored.get("source_text"),
        confidence=float(stored.get("confidence") or 0),
        verified=bool(stored.get("verified")),
        note=stored.get("note"),
    )


def diffs(
    db: Session, extraction: Extraction, contract: Contract | None, today: date
) -> list[ex.FieldDiff]:
    """Suggestion next to the stored value; without a contract everything is new."""
    document = db.get(Document, extraction.document_id)
    targets, _ = targets_for_extraction(db, extraction, document, contract)
    suggestions = [stored_suggestion(extraction, t.key, t.label) for t in targets]
    current = current_values(db, contract, today) if contract is not None else {}
    return ex.compare(targets, suggestions, current)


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

    provider_values = {
        k.removeprefix(ex.PROVIDER_PREFIX): v
        for k, v in suggested.items()
        if k.startswith(ex.PROVIDER_PREFIX) and by_key[k].status != ex.DiffStatus.SAME
    }
    for key, value in suggested.items():
        if key.startswith(ex.PROVIDER_PREFIX):
            continue  # after the loop, once the provider is known
        if by_key[key].status == ex.DiffStatus.SAME:
            sources[key] = SOURCE
            continue
        if key in COLUMNS:
            if key in DATE_COLUMNS:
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

    if provider_values:
        provider = db.get(Provider, contract.provider_id) if contract.provider_id else None
        if provider is None:
            raise ApplyError("Anbieterdaten brauchen einen Anbieter am Vertrag")
        update_provider(db, user, provider, provider_values, only_empty=False)
        changed += [ex.PROVIDER_PREFIX + k for k in provider_values]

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


def update_provider(
    db: Session, user: User, provider: Provider, values: dict[str, object], only_empty: bool
) -> list[str]:
    """Write provider master data read from a document; returns the changed fields.

    `only_empty` keeps stored values (new contract from a document: the review
    compared against nothing, so an existing provider must not be overwritten).
    """
    before, after = {}, {}
    for field, value in values.items():
        if field not in PROVIDER_FIELDS or value in (None, ""):
            continue
        current = getattr(provider, field)
        if current == value or (only_empty and current not in (None, "")):
            continue
        before[field], after[field] = current, value
        setattr(provider, field, value)
    if after:
        svc.audit(db, user.household_id, user.id, "provider", provider.id, before, after)
    return list(after)


INT_COLUMNS = ("min_term_months", "renewal_months", "notice_amount", "payment_frequency_months")


def column_value(key: str, value: object) -> object:
    """Suggestion value converted for the contract column."""
    if key in DATE_COLUMNS:
        return date.fromisoformat(str(value))
    if key in INT_COLUMNS:
        return int(float(str(value)))
    return value


def provider_by_name(db: Session, household_id: uuid.UUID, name: str) -> Provider:
    name = name.strip()
    provider = db.scalar(
        select(Provider).where(Provider.household_id == household_id, Provider.name.ilike(name))
    )
    if provider is None:
        provider = Provider(household_id=household_id, name=name)
        db.add(provider)
        db.flush()
    return provider


def custom_values(values: dict[str, object], contract_type: ContractType | None) -> dict:
    """Type-specific suggestions as stored values ("ja"/"nein" become booleans)."""
    definitions = (
        [FieldDefinition.from_json(d) for d in (contract_type.field_definitions or [])]
        if contract_type
        else []
    )
    result = dict(values)
    for d in definitions:
        if d.type.value == "bool" and result.get(d.key) in ("ja", "nein"):
            result[d.key] = result[d.key] == "ja"
    return result
