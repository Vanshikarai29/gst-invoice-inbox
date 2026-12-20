"""Offline reader for the layout of the sample invoices. It is not a general invoice parser."""

FIELDS = {"Supplier Name": "supplier_name", "Supplier Gstin": "supplier_gstin", "Buyer Gstin": "buyer_gstin",
          "Invoice Number": "invoice_number", "Invoice Date": "invoice_date", "Place Of Supply": "place_of_supply",
          "Taxable Value": "taxable_value", "Cgst": "cgst", "Sgst": "sgst", "Igst": "igst",
          "Round Off": "round_off", "Total": "total"}
LINE_KEYS = ("description", "hsn", "quantity", "rate", "amount")


def parse_sample_layout(text: str):
    """Return the invoice fields as a dict, or None when the text is not in the sample layout."""
    found, items, in_lines = {}, [], False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("Description |"):
            in_lines = True
        elif in_lines:
            parts = [part.strip() for part in line.split("|")]
            if len(parts) == len(LINE_KEYS):
                items.append(dict(zip(LINE_KEYS, parts)))
        else:
            label, colon, value = line.partition(":")
            if colon and label.strip() in FIELDS:
                found[FIELDS[label.strip()]] = value.strip()
    if len(found) != len(FIELDS) or not items:
        return None
    return {**found, "line_items": items}
