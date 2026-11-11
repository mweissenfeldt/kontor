import pytest

from app.domain.contract_types import TermsError, check_default_terms, field_changes, make_key


def test_valid_terms_pass_and_empty_values_drop():
    terms = {
        "min_term_months": 12,
        "renewal_months": None,
        "notice_amount": 1,
        "notice_unit": "months",
    }
    assert check_default_terms(terms) == {
        "min_term_months": 12,
        "notice_amount": 1,
        "notice_unit": "months",
    }
    assert check_default_terms({"notice_basis": "month_end"}) == {"notice_basis": "month_end"}


@pytest.mark.parametrize(
    "terms",
    [
        {"notice_unit": "jahre", "notice_amount": 1},
        {"min_term_months": -1},
        {"min_term_months": "12"},
        {"renewal_months": True},
        {"price": 5},
        {"notice_amount": 3},
        {"notice_unit": "months"},
    ],
)
def test_invalid_terms_are_refused(terms):
    with pytest.raises(TermsError):
        check_default_terms(terms)


def test_field_changes():
    old = [
        {"key": "a", "label": "A", "type": "number"},
        {"key": "b", "label": "B", "type": "text"},
        {"key": "c", "label": "C", "type": "date"},
    ]
    new = [
        {"key": "a", "label": "Neu A", "type": "number", "unit": "kW"},
        {"key": "c", "label": "C", "type": "text"},
        {"key": "d", "label": "D", "type": "text"},
    ]
    changes = field_changes(old, new)
    assert [d.key for d in changes.removed] == ["b"]
    assert [d.key for d in changes.retyped] == ["c"]


def test_make_key():
    assert make_key("Business", set()) == "business"
    assert make_key("Haus & Garten", set()) == "haus_garten"
    assert make_key("Größere Ausgaben", set()) == "groessere_ausgaben"
    assert make_key("Business", {"business"}) == "business_2"
    assert make_key("Business", {"business", "business_2"}) == "business_3"
    assert make_key("!!!", set()) == "bereich"
    assert len(make_key("x" * 80, set())) <= 32
