"""CSV, monthly register and Tally voucher exports for approved invoices."""
import csv
import io
import re
from decimal import Decimal
from xml.etree import ElementTree as ET

COLUMNS = ["invoice_date", "invoice_number", "supplier_name", "supplier_gstin", "buyer_gstin",
           "place_of_supply", "taxable_value", "cgst", "sgst", "igst", "round_off", "total"]
MONEY = COLUMNS[6:]
LEDGERS = {"purchase": "Purchases", "cgst": "Input CGST", "sgst": "Input SGST",
           "igst": "Input IGST", "round_off": "Round Off"}


def safe(value) -> str:
    """Stop spreadsheet programs from running text such as =HYPERLINK(...) as a formula."""
    text = str(value or "")
    return "'" + text if text and text[0] in "=+-@\t\r" else text


def _csv(header, lines) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(header)
    writer.writerows(lines)
    return out.getvalue()


def _row(invoice):
    return [safe(invoice[c]) if c in ("invoice_number", "supplier_name") else invoice[c] for c in COLUMNS]


def invoices_csv(invoices) -> str:
    return _csv(COLUMNS, [_row(i) for i in invoices])


def register_csv(invoices) -> str:
    totals = {c: sum((Decimal(i[c] or 0) for i in invoices), Decimal(0)) for c in MONEY}
    last = ["TOTAL", f"{len(invoices)} invoices", "", "", "", ""] + [f"{totals[c]:.2f}" for c in MONEY]
    return _csv(COLUMNS, [_row(i) for i in invoices] + [last])


def _text(value) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value or ""))


def _entry(parent, ledger, amount: Decimal, debit: bool):
    entry = ET.SubElement(parent, "ALLLEDGERENTRIES.LIST")
    ET.SubElement(entry, "LEDGERNAME").text = ledger
    ET.SubElement(entry, "ISDEEMEDPOSITIVE").text = "Yes" if debit else "No"
    ET.SubElement(entry, "AMOUNT").text = f"{-amount if debit else amount:.2f}"


def tally_xml(invoices, company: str) -> str:
    """One Purchase voucher per invoice. Debits are negative, credits positive, as Tally expects."""
    root = ET.Element("ENVELOPE")
    ET.SubElement(ET.SubElement(root, "HEADER"), "TALLYREQUEST").text = "Import Data"
    data = ET.SubElement(ET.SubElement(root, "BODY"), "IMPORTDATA")
    request = ET.SubElement(data, "REQUESTDESC")
    ET.SubElement(request, "REPORTNAME").text = "Vouchers"
    ET.SubElement(ET.SubElement(request, "STATICVARIABLES"), "SVCURRENTCOMPANY").text = _text(company)
    messages = ET.SubElement(data, "REQUESTDATA")
    for inv in invoices:
        voucher = ET.SubElement(ET.SubElement(messages, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"}),
                                "VOUCHER", {"VCHTYPE": "Purchase", "ACTION": "Create"})
        for tag, value in (("DATE", inv["invoice_date"].replace("-", "")), ("VOUCHERTYPENAME", "Purchase"),
                           ("VOUCHERNUMBER", inv["invoice_number"]), ("REFERENCE", inv["invoice_number"]),
                           ("PARTYLEDGERNAME", inv["supplier_name"]), ("PARTYGSTIN", inv["supplier_gstin"]),
                           ("PLACEOFSUPPLY", inv["place_of_supply"])):
            ET.SubElement(voucher, tag).text = _text(value)
        taxable, total = Decimal(inv["taxable_value"]), Decimal(inv["total"])
        taxes = {k: Decimal(inv[k] or 0) for k in ("cgst", "sgst", "igst")}
        _entry(voucher, _text(inv["supplier_name"]), total, debit=False)
        _entry(voucher, LEDGERS["purchase"], taxable, debit=True)
        for key, amount in taxes.items():
            if amount:
                _entry(voucher, LEDGERS[key], amount, debit=True)
        # Round off is whatever balances the voucher exactly.
        balance = total - taxable - sum(taxes.values())
        if balance:
            _entry(voucher, LEDGERS["round_off"], abs(balance), debit=balance > 0)
    ET.indent(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")
