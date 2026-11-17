"""Tariff comparison: build the query from a contract, run Hermes, store offers."""

import logging
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.domain import tariffs as tf
from app.integrations.hermes import HermesClient, HermesError
from app.models import Contract, ContractObject, ContractType, Household, TariffSearch
from app.models.contracts import ExtractionStatus, PriceKind
from app.services import contracts as svc
from app.services import optimization as opt_svc

log = logging.getLogger(__name__)


def client_from_settings(settings: Settings | None = None) -> HermesClient | None:
    s = settings or get_settings()
    if not (s.hermes_url and s.hermes_key):
        return None
    return HermesClient(s.hermes_url, s.hermes_key, s.hermes_timeout_seconds)


def default_postcode(db: Session, household_id: uuid.UUID) -> str | None:
    household = db.get(Household, household_id)
    return tf.postcode_from(household.sender_address if household else None)


def _price(contract: Contract, kind: PriceKind, today: date) -> Decimal | None:
    for p in svc.current_prices(contract.prices, today):
        if p.kind == kind:
            if kind == PriceKind.UNIT_PRICE:
                return p.amount
            return (p.amount / p.interval_months).quantize(Decimal("0.01"))
    return None


def query_for(db: Session, contract: Contract, postcode: str | None, today: date) -> tf.TariffQuery:
    ctype = db.get(ContractType, contract.contract_type_id) if contract.contract_type_id else None
    objects = set(
        db.scalars(
            select(ContractObject.object_id).where(ContractObject.contract_id == contract.id)
        )
    )
    kwh = None
    if objects:
        usage = opt_svc._consumption_kwh(db, contract.household_id, today)
        kwh = next((usage[o] for o in objects if o in usage), None)
    return tf.TariffQuery(
        type_name=ctype.name if ctype else "Vertrag",
        postcode=postcode or None,
        yearly_kwh=kwh.quantize(Decimal("1")) if kwh is not None else None,
        monthly_cost=svc.monthly_cost(contract.prices, today),
        unit_price=_price(contract, PriceKind.UNIT_PRICE, today),
        base_price_month=_price(contract, PriceKind.BASE_PRICE, today),
    )


def start(
    db: Session, user_id: uuid.UUID, contract: Contract, query: tf.TariffQuery, today: date
) -> TariffSearch:
    monthly = svc.monthly_cost(contract.prices, today)
    search = TariffSearch(
        household_id=contract.household_id,
        contract_id=contract.id,
        status=ExtractionStatus.RUNNING,
        query=query.sent(),
        current_yearly=(monthly * 12).quantize(Decimal("0.01")) if monthly else None,
        started_by_id=user_id,
    )
    db.add(search)
    db.flush()
    return search


def run(db: Session, search_id: uuid.UUID, client: HermesClient) -> None:
    """Ask Hermes; never raises, failures end up in `search.error`."""
    search = db.get(TariffSearch, search_id)
    q = search.query
    query = tf.TariffQuery(
        type_name=q.get("contract_type", "Vertrag"),
        postcode=q.get("postcode"),
        yearly_kwh=Decimal(str(q["yearly_kwh"])) if q.get("yearly_kwh") else None,
        monthly_cost=Decimal(str(q["monthly_cost_eur"])) if q.get("monthly_cost_eur") else None,
        unit_price=Decimal(str(q["unit_price_eur_kwh"])) if q.get("unit_price_eur_kwh") else None,
        base_price_month=(
            Decimal(str(q["base_price_eur_month"])) if q.get("base_price_eur_month") else None
        ),
    )
    try:
        answer = client.ask(tf.build_prompt(query))
        search.raw_response = answer[:20_000]
        offers = tf.parse_offers(answer, search.current_yearly, query.yearly_kwh)
        search.offers = [o.to_json() for o in offers]
        search.status = ExtractionStatus.DONE
        if not offers:
            search.error = "Hermes hat keine Alternative mit Quelle und Preis genannt"
    except HermesError as exc:
        search.status = ExtractionStatus.FAILED
        search.error = str(exc)
    except Exception as exc:  # pragma: no cover - keep the search from hanging in "running"
        log.exception("tariff search %s failed", search_id)
        search.status = ExtractionStatus.FAILED
        search.error = f"Unerwarteter Fehler: {exc.__class__.__name__}"
    search.finished_at = datetime.now(UTC)
    db.commit()
