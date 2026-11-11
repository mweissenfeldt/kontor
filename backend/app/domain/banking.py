"""Bank statement import: read exports, match debits to contracts, infer rhythm.

Pure module without database access (SPEC.md, Stufe 4 "Kontoabgleich", file
import as the first step). Supported files:

- DKB (web banking since 2023): ";"-separated, a few preamble lines, then
  "Buchungsdatum";…;"Betrag (€)";"Gläubiger-ID";"Mandatsreferenz";…
  Dates as dd.mm.yy, rows with status "Vorgemerkt" are skipped.
- C24: ","-separated with the header Transaktionstyp,Buchungsdatum,…,Betrag,
  Zahlungsempfänger,IBAN,…,Verwendungszweck,Beschreibung,… It has no columns
  for creditor ID and mandate reference; both are searched in the purpose text.
- Other banks: any CSV whose header has "Buchungsdatum"/"Buchungstag" and
  "Betrag" (column names matched loosely).

Nothing here stores transactions; the caller keeps only matched bookings.
"""

from __future__ import annotations

import csv
import io
import re
import statistics
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


class BankFileError(ValueError):
    """The file cannot be read; message in German for the UI."""


@dataclass(frozen=True)
class Transaction:
    booked_on: date
    amount: Decimal  # negative = money leaving the account
    counterparty: str
    iban: str | None
    creditor_id: str | None
    mandate_reference: str | None
    purpose: str
    kind: str
    account: str


# --- parsing -----------------------------------------------------------------

_COLUMNS = {
    "date": ("buchungsdatum", "buchungstag", "datum"),
    "amount": ("betrag (€)", "betrag (eur)", "betrag", "umsatz"),
    "payee": (
        "zahlungsempfänger*in",
        "zahlungsempfänger",
        "empfänger",
        "begünstigter",
        "beguenstigter",
    ),
    "payer": ("zahlungspflichtige*r", "zahlungspflichtiger", "auftraggeber"),
    "name": ("name", "beguenstigter/zahlungspflichtiger", "begünstigter/zahlungspflichtiger"),
    "iban": ("iban", "kontonummer/iban", "iban gegenkonto"),
    "creditor": ("gläubiger-id", "glaeubiger-id", "gläubiger id", "glaeubigerid", "gläubigerid"),
    "mandate": ("mandatsreferenz", "mandat"),
    "purpose": ("verwendungszweck",),
    "description": ("beschreibung", "buchungstext"),
    "kind": ("umsatztyp", "transaktionstyp", "buchungstext"),
    "status": ("status",),
    "account": ("kontoname",),
}

_MANDATE = re.compile(
    r"(?:MREF\+|Mandat(?:sreferenz|sref|s-ref|-ref|ref)?\.?\s*[:.]?\s*)"
    r"([A-Za-z0-9][A-Za-z0-9\-/.+]{2,34})",
    re.IGNORECASE,
)
_CREDITOR = re.compile(r"\b([A-Z]{2}\d{2}ZZZ[0-9A-Z]{1,28})\b")


def _norm_header(cell: str) -> str:
    return cell.strip().strip('"').strip().lower()


def _find(header: list[str], key: str) -> int | None:
    for candidate in _COLUMNS[key]:
        if candidate in header:
            return header.index(candidate)
    return None


def _date(text: str) -> date:
    text = text.strip()
    for fmt in ("%d.%m.%y", "%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise BankFileError(f"Datum „{text}“ nicht lesbar")


def _amount(text: str) -> Decimal:
    raw = text.replace("€", "").replace("EUR", "").replace("\xa0", "").replace(" ", "").strip()
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    try:
        return Decimal(raw)
    except InvalidOperation:
        raise BankFileError(f"Betrag „{text}“ nicht lesbar") from None


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def parse(filename: str, content: str) -> list[Transaction]:
    """Transactions of one export file; raises BankFileError with a German message."""
    content = content.lstrip("﻿")
    lines = content.splitlines()
    start = next(
        (
            i
            for i, line in enumerate(lines)
            if ("buchungsdatum" in line.lower() or "buchungstag" in line.lower())
            and "betrag" in line.lower()
        ),
        None,
    )
    if start is None:
        raise BankFileError(
            f"{filename}: keine Kopfzeile mit „Buchungsdatum“ und „Betrag“ gefunden. "
            "Bitte den Umsatz-Export als CSV aus dem Online-Banking verwenden."
        )
    header_line = lines[start]
    delimiter = ";" if header_line.count(";") >= header_line.count(",") else ","
    rows = list(csv.reader(io.StringIO("\n".join(lines[start:])), delimiter=delimiter))
    header = [_norm_header(c) for c in rows[0]]
    col = {key: _find(header, key) for key in _COLUMNS}
    if col["date"] is None or col["amount"] is None:
        raise BankFileError(f"{filename}: Spalten „Buchungsdatum“ und „Betrag“ fehlen")

    def get(row: list[str], key: str) -> str:
        idx = col[key]
        return row[idx].strip() if idx is not None and idx < len(row) else ""

    transactions = []
    for number, row in enumerate(rows[1:], start=start + 2):
        if not any(cell.strip() for cell in row):
            continue
        if get(row, "status").lower().startswith("vorgemerkt"):
            continue
        try:
            booked_on = _date(get(row, "date"))
            amount = _amount(get(row, "amount"))
        except BankFileError as exc:
            raise BankFileError(f"{filename}, Zeile {number}: {exc}") from None
        counterparty = (
            (get(row, "payee") if amount < 0 else get(row, "payer"))
            or get(row, "payee")
            or get(row, "payer")
            or get(row, "name")
        )
        purpose = " ".join(p for p in (get(row, "purpose"), get(row, "description")) if p)
        mandate = _clean(get(row, "mandate"))
        if mandate is None and (found := _MANDATE.search(purpose)):
            mandate = found.group(1).rstrip(".")
        creditor = _clean(get(row, "creditor"))
        if creditor is None and (found := _CREDITOR.search(purpose)):
            creditor = found.group(1)
        transactions.append(
            Transaction(
                booked_on=booked_on,
                amount=amount,
                counterparty=counterparty,
                iban=_clean(get(row, "iban").replace(" ", "")),
                creditor_id=creditor,
                mandate_reference=mandate,
                purpose=purpose,
                kind=get(row, "kind"),
                account=get(row, "account") or filename,
            )
        )
    return transactions


# --- matching ----------------------------------------------------------------


@dataclass(frozen=True)
class ContractRef:
    id: str
    title: str
    provider_name: str | None = None
    provider_iban: str | None = None
    provider_creditor_id: str | None = None
    mandate_reference: str | None = None
    payment_frequency_months: int | None = None
    payment_due_date: date | None = None
    expected_amount: Decimal | None = None  # fixed cost for `expected_months`
    expected_months: int = 1
    cancelled_to: date | None = None


@dataclass(frozen=True)
class Match:
    contract_id: str
    method: str  # Mandatsreferenz, IBAN, Gläubiger-ID, Name


_LEGAL = {"gmbh", "ag", "se", "kg", "kgaa", "co", "ohg", "mbh", "ev", "e", "v", "und", "der", "die"}


def _key(text: str | None) -> str:
    return re.sub(r"\s+", "", (text or "")).upper()


def _tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower())
    words = re.findall(r"[a-z0-9äöüß]+", text)
    return [w for w in words if w not in _LEGAL and len(w) >= 3]


def _by_amount(candidates: list[ContractRef], amount: Decimal) -> list[ContractRef]:
    """Narrow candidates of one provider to those whose expected payment fits."""
    fitting = []
    for ref in candidates:
        if ref.expected_amount is None:
            continue
        months = ref.payment_frequency_months or ref.expected_months
        expected = ref.expected_amount / ref.expected_months * months
        if abs(abs(amount) - expected) <= max(Decimal("1"), expected * Decimal("0.05")):
            fitting.append(ref)
    return fitting


def _pick(candidates: list[ContractRef], amount: Decimal, method: str) -> Match | None:
    if len(candidates) == 1:
        return Match(candidates[0].id, method)
    if len(candidates) > 1:
        fitting = _by_amount(candidates, amount)
        if len(fitting) == 1:
            return Match(fitting[0].id, method)
    return None


def match(transactions: list[Transaction], contracts: list[ContractRef]) -> list[Match | None]:
    """Contract per transaction (None if unclear); only money leaving the account."""
    by_mandate = {_key(c.mandate_reference): c for c in contracts if c.mandate_reference}
    results: list[Match | None] = []
    for t in transactions:
        if t.amount >= 0:
            results.append(None)
            continue
        if t.mandate_reference and _key(t.mandate_reference) in by_mandate:
            results.append(Match(by_mandate[_key(t.mandate_reference)].id, "Mandatsreferenz"))
            continue
        found = None
        if t.iban:
            same = [
                c for c in contracts if c.provider_iban and _key(c.provider_iban) == _key(t.iban)
            ]
            found = _pick(same, t.amount, "IBAN")
        if found is None and t.creditor_id:
            same = [
                c
                for c in contracts
                if c.provider_creditor_id and _key(c.provider_creditor_id) == _key(t.creditor_id)
            ]
            found = _pick(same, t.amount, "Gläubiger-ID")
        if found is None:
            words = set(_tokens(t.counterparty))
            same = [
                c
                for c in contracts
                if c.provider_name and (tokens := _tokens(c.provider_name)) and set(tokens) <= words
            ]
            found = _pick(same, t.amount, "Name")
        results.append(found)
    return results


# --- rhythm and suggestions --------------------------------------------------

_RHYTHMS = (1, 3, 6, 12)
_DAYS_PER_MONTH = 30.44


def infer_rhythm(dates: list[date]) -> int | None:
    """1, 3, 6 or 12 months if the bookings follow one of these rhythms."""
    days = sorted(set(dates))
    if len(days) < 2:
        return None
    gaps = [(b - a).days / _DAYS_PER_MONTH for a, b in zip(days, days[1:], strict=False)]
    median = statistics.median(gaps)
    best = min(_RHYTHMS, key=lambda r: abs(median - r) / r)
    if abs(median - best) / best > 0.25:
        return None
    if any(abs(g - best) / best > 0.35 for g in gaps):
        return None
    return best


@dataclass(frozen=True)
class Analysis:
    contract_id: str
    count: int
    first_booking: date
    last_booking: date
    every_months: int | None
    due_date: date
    last_amount: Decimal
    expected_payment: Decimal | None
    amount_differs: bool
    price_since: date  # first booking of the trailing run with the last amount
    mandate_reference: str | None  # suggestion when the contract has none or another
    creditor_id: str | None
    after_cancellation: int  # bookings after "gekündigt zum"


def _new(found: str | None, known: str | None) -> str | None:
    """`found` if it adds something to `known`."""
    return found if found and _key(found) != _key(known) else None


def analyze(ref: ContractRef, transactions: list[Transaction]) -> Analysis:
    txs = sorted(transactions, key=lambda t: t.booked_on)
    last = txs[-1]
    every = infer_rhythm([t.booked_on for t in txs]) or ref.payment_frequency_months
    last_amount = abs(last.amount)
    expected = None
    if ref.expected_amount is not None:
        months = every or ref.expected_months
        expected = (ref.expected_amount / ref.expected_months * months).quantize(Decimal("0.01"))
    differs = expected is not None and abs(last_amount - expected) > max(
        Decimal("1"), expected * Decimal("0.01")
    )
    since = last.booked_on
    for t in reversed(txs):
        if abs(abs(t.amount) - last_amount) > Decimal("0.01"):
            break
        since = t.booked_on
    mandate = next((t.mandate_reference for t in reversed(txs) if t.mandate_reference), None)
    creditor = next((t.creditor_id for t in reversed(txs) if t.creditor_id), None)
    return Analysis(
        contract_id=ref.id,
        count=len(txs),
        first_booking=txs[0].booked_on,
        last_booking=last.booked_on,
        every_months=every,
        due_date=last.booked_on,
        last_amount=last_amount,
        expected_payment=expected,
        amount_differs=differs,
        price_since=since,
        mandate_reference=mandate
        if mandate and _key(mandate) != _key(ref.mandate_reference)
        else None,
        creditor_id=creditor
        if creditor and _key(creditor) != _key(ref.provider_creditor_id)
        else None,
        after_cancellation=sum(
            1 for t in txs if ref.cancelled_to is not None and t.booked_on > ref.cancelled_to
        ),
    )


@dataclass(frozen=True)
class RecurringGroup:
    key: str
    counterparty: str
    count: int
    every_months: int | None
    last_booking: date
    last_amount: Decimal
    mandate_reference: str | None
    creditor_id: str | None
    iban: str | None
    dates: list[date] = field(default_factory=list)


def group_key(t: Transaction) -> str:
    if t.mandate_reference:
        return f"m:{_key(t.mandate_reference)}"
    words = " ".join(_tokens(t.counterparty))
    return f"n:{words or t.counterparty.strip().lower()}"


def recurring_unmatched(transactions: list[Transaction]) -> list[RecurringGroup]:
    """Debits without contract that look recurring: SEPA debits, or a regular rhythm."""
    groups: dict[str, list[Transaction]] = {}
    for t in transactions:
        if t.amount < 0:
            groups.setdefault(group_key(t), []).append(t)
    result = []
    for key, txs in groups.items():
        txs.sort(key=lambda t: t.booked_on)
        dates = [t.booked_on for t in txs]
        every = infer_rhythm(dates)
        mandate = next((t.mandate_reference for t in txs if t.mandate_reference), None)
        if not (mandate or (len(txs) >= 2 and every)):
            continue
        name = Counter(t.counterparty for t in txs).most_common(1)[0][0]
        result.append(
            RecurringGroup(
                key=key,
                counterparty=name,
                count=len(txs),
                every_months=every,
                last_booking=txs[-1].booked_on,
                last_amount=abs(txs[-1].amount),
                mandate_reference=mandate,
                creditor_id=next((t.creditor_id for t in txs if t.creditor_id), None),
                iban=next((t.iban for t in txs if t.iban), None),
                dates=dates,
            )
        )
    return sorted(
        result, key=lambda g: (-(g.last_amount * 12 / (g.every_months or 12)), g.counterparty)
    )
