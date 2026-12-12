import pytest

from app.gstin import check_digit
from app.rules import duplicate_key, validate
from tools.generate import make_invoice, plant


class FirstChoice:
    """Predictable stand-in for random.Random."""
    def randrange(self, _): return 0
    def randint(self, low, _): return low
    def sample(self, values, count): return values[:count]


def problems_for(error):
    invoice = make_invoice(0, FirstChoice())
    client = invoice["buyer_gstin"]
    plant(invoice, error)
    return {rule for rule, _ in validate(invoice, invoice["line_items"], client)}


@pytest.mark.parametrize("error, expected", [
    (None, set()), ("bad_checksum", {"gstin"}), ("tax_split", {"tax_split"}), ("wrong_total", {"total"})])
def test_planted_errors(error, expected):
    assert problems_for(error) == expected


@pytest.mark.parametrize("field, value, rule", [
    ("cgst", "1.00", "tax_equal"), ("round_off", "2.00", "rounding"), ("taxable_value", "1.00", "taxable"),
    ("invoice_number", "", "missing"), ("place_of_supply", "99", "place"), ("total", "abc", "number"),
    ("invoice_date", "2026-02-30", "date"), ("buyer_gstin", "27AAPFU0939F1ZV", "buyer")])
def test_each_rule(field, value, rule):
    invoice = make_invoice(0, FirstChoice())
    client = invoice["buyer_gstin"]
    invoice[field] = value
    assert rule in {r for r, _ in validate(invoice, invoice["line_items"], client)}


def test_duplicates_follow_the_financial_year():
    gstin = "27AAPFU0939F1Z" + check_digit("27AAPFU0939F1Z")
    first = duplicate_key(gstin, "INV/001", "2026-04-01")
    assert first == duplicate_key(gstin, "inv-001", "2027-03-31")
    assert first != duplicate_key(gstin, "INV/001", "2027-04-01")
