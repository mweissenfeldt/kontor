from datetime import date
from decimal import Decimal

from app.domain.digest import Care, Due, Payment, Saving, build, care_reason

TODAY = date(2026, 12, 1)
BASE = "https://kontor.example"


def pay(title, due, amount, every=12):
    return Payment(title, due, Decimal(amount), f"{BASE}/vertraege/{title}", every)


def test_payments_in_window_above_threshold_sorted_by_date():
    payments = [
        pay("Kfz-Versicherung", date(2026, 12, 20), "612.40"),
        pay("Netflix", date(2026, 12, 5), "19.99"),  # below 100 €
        pay("Wartung", date(2026, 12, 10), "239.00"),
        pay("Grundsteuer", date(2027, 2, 15), "180.00"),  # after six weeks
        pay("Leasing", date(2026, 12, 1), "497.71", every=1),  # monthly routine
    ]
    digest = build("Marco", TODAY, payments, [], [], [], base_url=BASE)
    assert [p.title for p in digest.payments] == ["Wartung", "Kfz-Versicherung"]
    assert "Große Zahlungen bis 12.01.2027 (ab 100 €)" in digest.text
    assert "10.12.2026  239,00 €  Wartung" in digest.text
    assert "Zusammen: 851,40 €" in digest.text


def test_dues_within_60_days_with_decision_state():
    dues = [
        Due("Netflix", date(2027, 1, 15), "Kündigen bis", f"{BASE}/n", "Entscheidung offen"),
        Due("Strom", date(2027, 3, 1), "Kündigen bis", f"{BASE}/vertraege/s", None),  # too late
        Due("Auto", date(2026, 12, 3), "Prüfung/TÜV", f"{BASE}/vertraege/a", None),
    ]
    digest = build("Marco", TODAY, [], dues, [], [], base_url=BASE)
    assert [d.title for d in digest.dues] == ["Auto", "Netflix"]
    assert "Fristen und Termine bis 30.01.2027" in digest.text
    assert "15.01.2027  Kündigen bis: Netflix (Entscheidung offen)" in digest.text


def test_savings_sorted_with_total_and_limit():
    savings = [
        Saving(f"Abo {i}", "Nutzt ihr das noch?", Decimal(i * 10), f"{BASE}/v/{i}")
        for i in range(1, 8)
    ]
    savings.append(Saving("Ohne Betrag", "Doppelt versichert?", None, f"{BASE}/v/x"))
    digest = build("Marco", TODAY, [], [], savings, [], base_url=BASE)
    assert "Sparhinweise (zusammen etwa 280,00 € im Jahr)" in digest.text
    assert "Abo 7: Nutzt ihr das noch? – etwa 70,00 € im Jahr" in digest.text
    assert "Abo 1:" not in digest.text  # only the five largest
    assert "und 3 weitere" in digest.text


def test_care_list_is_short_with_link_to_all():
    care = [Care(f"Vertrag {i}", "Preis fehlt", f"{BASE}/v/{i}") for i in range(12)]
    digest = build("Marco", TODAY, [], [], [], care, base_url=BASE)
    assert "Angaben fehlen (12 Verträge)" in digest.text
    assert digest.text.count("Preis fehlt") == 5
    assert f"Alle anzeigen: {BASE}/vertraege?pflege=1" in digest.text


def test_subject_and_greeting():
    payments = [pay("Wartung", date(2026, 12, 10), "239")]
    digest = build("Anna", TODAY, payments, [], [], [], base_url=BASE)
    assert digest.subject == "Kontor im Dezember: 1 große Zahlung"
    assert digest.text.startswith("Hallo Anna,")
    assert not digest.empty


def test_empty_digest():
    digest = build("Marco", TODAY, [], [], [], [], base_url=BASE)
    assert digest.empty
    assert digest.subject == "Kontor im Dezember: nichts Dringendes"
    assert "Diesen Monat steht nichts an." in digest.text


def test_care_reason_matches_the_app():
    base = dict(
        status="active",
        not_cancellable=False,
        cancelled=False,
        term_end=None,
        notice_amount=None,
        start_date=None,
        every_months=1,
        monthly_cost=Decimal("10"),
        payment_due_date=None,
    )
    assert care_reason(**base) == "Kündigungsfrist fehlt"
    assert care_reason(**{**base, "notice_amount": 3}) == "Vertragsbeginn fehlt"
    assert care_reason(**{**base, "notice_amount": 3, "every_months": 12}) == (
        "Vertragsbeginn oder Fälligkeit fehlt"
    )
    ok = {**base, "term_end": date(2027, 1, 1)}
    assert care_reason(**ok) is None
    assert care_reason(**{**ok, "monthly_cost": None}) == "Preis fehlt"
    assert care_reason(**{**ok, "every_months": 12}) == "Fälligkeit fehlt"
    assert care_reason(**{**base, "status": "ended"}) is None
    assert care_reason(**{**base, "not_cancellable": True}) is None
