"""GST checks. Each problem is a (rule, message) pair that staff can act on."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from app.gstin import is_valid

STATE_CODES = {f"{n:02}" for n in range(1, 39)} | {"97"}
TOLERANCE = Decimal("0.01")
REQUIRED = ("supplier_gstin", "buyer_gstin", "invoice_number", "invoice_date",
            "place_of_supply", "taxable_value", "total")
LABELS = {"supplier_gstin": "Supplier GSTIN", "buyer_gstin": "Buyer GSTIN", "cgst": "CGST",
          "sgst": "SGST", "igst": "IGST"}


def label(field):
    return LABELS.get(field, field.replace("_", " ").capitalize())


def number(value):
    try:
        result = Decimal(value or "0")
    except InvalidOperation:
        return None
    return result if result.is_finite() else None


def validate(invoice: dict, items: list[dict], client_gstin: str) -> list[tuple[str, str]]:
    problems = [("missing", f"{label(f)} is missing.") for f in REQUIRED if not invoice[f]]

    for field in ("supplier_gstin", "buyer_gstin"):
        if invoice[field] and not is_valid(invoice[field]):
            problems.append(("gstin", f"{label(field)} {invoice[field]} has a wrong format or check digit."))
    if invoice["buyer_gstin"] and invoice["buyer_gstin"] != client_gstin:
        problems.append(("buyer", f"Buyer GSTIN does not match this client's GSTIN {client_gstin}."))
    if invoice["invoice_date"]:
        try:
            date.fromisoformat(invoice["invoice_date"])
        except ValueError:
            problems.append(("date", f"Invoice date {invoice['invoice_date']} is not a valid date."))

    amounts = {f: number(invoice[f]) for f in ("taxable_value", "cgst", "sgst", "igst", "round_off", "total")}
    unreadable = [f for f, value in amounts.items() if value is None]
    problems += [("number", f"{label(f)} is not a number.") for f in unreadable]

    place, supplier_state = invoice["place_of_supply"], invoice["supplier_gstin"][:2]
    if place and place not in STATE_CODES:
        problems.append(("place", f"Place of supply {place} is not a state code."))
    if unreadable:
        return problems
    taxable, cgst, sgst, igst, round_off, total = amounts.values()

    if place in STATE_CODES and supplier_state in STATE_CODES:
        if place == supplier_state and (igst or not (cgst or sgst)) and (igst or taxable):
            problems.append(("tax_split", "Supply within one state needs CGST and SGST, not IGST."))
        if place != supplier_state and (cgst or sgst or not igst) and (cgst or sgst or taxable):
            problems.append(("tax_split", "Supply between states needs IGST, not CGST and SGST."))
    if abs(cgst - sgst) > TOLERANCE:
        problems.append(("tax_equal", f"CGST {cgst} and SGST {sgst} should be equal."))

    line_total, lines_readable = Decimal(0), bool(items)
    for row, item in enumerate(items, 1):
        quantity, rate, amount = (number(item[f]) for f in ("quantity", "rate", "amount"))
        if None in (quantity, rate, amount):
            problems.append(("line", f"Line {row} has a value that is not a number."))
            lines_readable = False
            continue
        line_total += amount
        if abs(quantity * rate - amount) > TOLERANCE:
            problems.append(("line", f"Line {row}: {quantity} x {rate} does not equal {amount}."))
    if lines_readable and abs(line_total - taxable) > TOLERANCE:
        problems.append(("taxable", f"Lines add up to {line_total}, but taxable value is {taxable}."))

    if abs(round_off) > Decimal("0.50"):
        problems.append(("rounding", f"Round off {round_off} is more than 0.50."))
    expected = taxable + cgst + sgst + igst + round_off
    if abs(expected - total) > TOLERANCE:
        problems.append(("total", f"Total should be {expected}, but the invoice says {total}."))
    return problems


def duplicate_key(supplier_gstin: str, invoice_number: str, invoice_date: str):
    """Same supplier, number and April-to-March financial year. None if any part is unusable."""
    try:
        issued = date.fromisoformat(invoice_date)
    except ValueError:
        return None
    cleaned = re.sub(r"[^A-Z0-9]", "", invoice_number.upper())
    if not (supplier_gstin and cleaned):
        return None
    return supplier_gstin, cleaned, issued.year - (issued.month < 4)
