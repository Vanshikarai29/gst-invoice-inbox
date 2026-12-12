"""Create 150 synthetic invoices with planted errors and a ground-truth file."""
import io
import json
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pdfplumber
from PIL import ImageFilter
from reportlab.pdfgen import canvas

from app.db import SAMPLE_CLIENTS
from app.gstin import ALPHABET, check_digit

OUT = Path("samples")
ERRORS = {3: "bad_checksum", 7: "tax_split", 11: "wrong_total", 14: "duplicate"}  # by index % 15
SUPPLIERS = [("Meera Paper Co", "09"), ("Kiran Hardware", "07"), ("Sahyadri Supplies", "27")]
GOODS = [("A4 paper ream", "4802"), ("Steel bolts box", "7318"), ("Cotton cloth roll", "5208")]
CENT = Decimal("0.01")


def with_check(stem):
    return stem + check_digit(stem)


def make_invoice(index, rng):
    client = index % 3
    buyer = with_check(SAMPLE_CLIENTS[client][1])
    name, state = SUPPLIERS[rng.randrange(3)]
    supplier = with_check(f"{state}AAAC{name[0]}{1000 + SUPPLIERS.index((name, state))}A1Z")
    items = []
    for description, hsn in rng.sample(GOODS, rng.randint(1, 3)):
        quantity, rate = rng.randint(1, 20), Decimal(rng.randint(5000, 90000)) / 100
        items.append({"description": description, "hsn": hsn, "quantity": str(quantity),
                      "rate": f"{rate:.2f}", "amount": f"{quantity * rate:.2f}"})
    taxable = sum(Decimal(i["amount"]) for i in items)
    intra = state == buyer[:2]
    half = (taxable * Decimal("0.09")).quantize(CENT, ROUND_HALF_UP)
    cgst = sgst = half if intra else Decimal(0)
    igst = Decimal(0) if intra else half * 2
    exact = taxable + cgst + sgst + igst
    total = exact.quantize(Decimal(1), ROUND_HALF_UP)
    return {"supplier_name": name, "supplier_gstin": supplier, "buyer_gstin": buyer,
            "invoice_number": f"INV/26-27/{index + 1:04}",
            "invoice_date": str(date(2026, 4, 1) + timedelta(days=rng.randrange(240))),
            "place_of_supply": buyer[:2], "taxable_value": f"{taxable:.2f}", "cgst": f"{cgst:.2f}",
            "sgst": f"{sgst:.2f}", "igst": f"{igst:.2f}", "round_off": f"{total - exact:.2f}",
            "total": f"{total:.2f}", "line_items": items}


def plant(invoice, error):
    if error == "bad_checksum":
        old = invoice["supplier_gstin"]
        invoice["supplier_gstin"] = old[:14] + ALPHABET[(ALPHABET.index(old[14]) + 1) % 36]
    elif error == "wrong_total":
        invoice["total"] = f"{Decimal(invoice['total']) + 100:.2f}"
    elif error == "tax_split":
        tax = sum(Decimal(invoice[k]) for k in ("cgst", "sgst", "igst"))
        if Decimal(invoice["igst"]):
            half = tax / 2
            invoice.update(cgst=f"{half:.2f}", sgst=f"{half:.2f}", igst="0.00")
        else:
            invoice.update(cgst="0.00", sgst="0.00", igst=f"{tax:.2f}")


def render(invoice):
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer)
    y = 800
    lines = ["TAX INVOICE (SYNTHETIC SAMPLE)"]
    lines += [f"{k.replace('_', ' ').title()}: {v}" for k, v in invoice.items() if k != "line_items"]
    lines += ["", "Description | HSN | Quantity | Rate | Amount"]
    lines += [" | ".join(item.values()) for item in invoice["line_items"]]
    for line in lines:
        page.drawString(60, y, line)
        y -= 22
    page.save()
    return buffer.getvalue()


def main():
    OUT.mkdir(exist_ok=True)
    rng = random.Random(2026)
    invoices, truth = [], []
    for index in range(150):
        error = ERRORS.get(index % 15)
        # Six places back is a clean invoice belonging to the same client.
        invoice = dict(invoices[index - 6]) if error == "duplicate" else make_invoice(index, rng)
        plant(invoice, error)
        invoices.append(invoice)
        pdf = render(invoice)
        photo = index % 5 == 4
        filename = f"invoice_{index + 1:03}.{'jpg' if photo else 'pdf'}"
        if photo:
            with pdfplumber.open(io.BytesIO(pdf)) as document:
                image = document.pages[0].to_image(resolution=150).original.convert("RGB")
            image = image.rotate(rng.uniform(-3, 3), expand=True, fillcolor=(90, 80, 70))
            image.filter(ImageFilter.GaussianBlur(0.6)).save(OUT / filename, quality=70)
        else:
            (OUT / filename).write_bytes(pdf)
        truth.append({"file": filename, "client": SAMPLE_CLIENTS[index % 3][0],
                      "planted_error": error, "expected": invoice})
    (OUT / "ground_truth.json").write_text(json.dumps(truth, indent=1))
    print(f"Wrote {len(truth)} invoices to {OUT}/")


if __name__ == "__main__":
    main()
