# Extraction accuracy

Invoices tried: 150; not extracted: 0

| Field | Correct | Accuracy |
|---|---|---|
| supplier_gstin | 146/150 | 97.3% |
| line_items | 146/150 | 97.3% |
| supplier_name | 150/150 | 100.0% |
| buyer_gstin | 150/150 | 100.0% |
| invoice_number | 150/150 | 100.0% |
| invoice_date | 150/150 | 100.0% |
| place_of_supply | 150/150 | 100.0% |
| taxable_value | 150/150 | 100.0% |
| cgst | 150/150 | 100.0% |
| sgst | 150/150 | 100.0% |
| igst | 150/150 | 100.0% |
| round_off | 150/150 | 100.0% |
| total | 150/150 | 100.0% |

## First 25 mistakes
- invoice_065.jpg supplier_gstin: expected '09AAACM1000A1ZI', got 'O9AAACM1000A1Z1'
- invoice_105.jpg supplier_gstin: expected '09AAACM1000A1ZI', got 'O9QAAACM1000A1Z1'
- invoice_120.jpg supplier_gstin: expected '09AAACM1000A1ZI', got 'OQMAAACM1000A1ZI'
- invoice_125.jpg supplier_gstin: expected '09AAACM1000A1ZI', got 'O9QAAACM1000A1Z1'
