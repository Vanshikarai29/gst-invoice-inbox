import csv
import io
import random
from decimal import Decimal
from xml.etree import ElementTree as ET

from app.exports import invoices_csv, register_csv, safe, tally_xml
from tools.generate import make_invoice


def sample(count=6):
    rng = random.Random(1)
    return [make_invoice(i, rng) for i in range(count)]


def test_register_total_matches_the_invoices():
    invoices = sample()
    rows = list(csv.reader(io.StringIO(register_csv(invoices))))
    assert rows[-1][0] == "TOTAL"
    assert Decimal(rows[-1][-1]) == sum(Decimal(i["total"]) for i in invoices)
    assert len(rows) == len(invoices) + 2


def test_csv_has_one_row_per_invoice():
    assert len(list(csv.reader(io.StringIO(invoices_csv(sample()))))) == 7


def test_spreadsheet_formulas_are_neutralised():
    assert safe('=HYPERLINK("http://x")').startswith("'") and safe("") == "" and safe("INV/1") == "INV/1"


def test_tally_vouchers_balance_and_parse():
    invoices = sample()
    invoices[0]["supplier_name"] = "Mehta & Sons <Pvt>"
    root = ET.fromstring(tally_xml(invoices, "Asha Traders").split("\n", 1)[1])
    vouchers = root.findall(".//VOUCHER")
    assert len(vouchers) == len(invoices)
    for voucher in vouchers:
        amounts = [Decimal(a.text) for a in voucher.findall("ALLLEDGERENTRIES.LIST/AMOUNT")]
        assert sum(amounts) == 0
    assert vouchers[0].find("PARTYLEDGERNAME").text == "Mehta & Sons <Pvt>"
