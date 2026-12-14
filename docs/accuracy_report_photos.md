# Extraction accuracy

Invoices tried: 30; not extracted: 0

| Field | Correct | Accuracy |
|---|---|---|
| line_items | 25/30 | 83.3% |
| supplier_gstin | 26/30 | 86.7% |
| supplier_name | 30/30 | 100.0% |
| buyer_gstin | 30/30 | 100.0% |
| invoice_number | 30/30 | 100.0% |
| invoice_date | 30/30 | 100.0% |
| place_of_supply | 30/30 | 100.0% |
| taxable_value | 30/30 | 100.0% |
| cgst | 30/30 | 100.0% |
| sgst | 30/30 | 100.0% |
| igst | 30/30 | 100.0% |
| round_off | 30/30 | 100.0% |
| total | 30/30 | 100.0% |

## Mistakes (first 40)
- invoice_020.jpg line_items: expected Cotton cloth roll|5208|16|479.60|7673.60, got Cotton cloth rofl|5208|16|479.60|7673.60
- invoice_035.jpg line_items: expected Steel bolts box|7318|9|132.41|1191.69, got Steel bolts box|7318|9|432.41|1191.69
- invoice_065.jpg supplier_gstin: expected '09AAACM1000A1ZI', got 'O9AAACM1000A1Z1'
- invoice_070.jpg line_items: expected Steel bolts box|7318|17|412.95|7020.15, got Steel bolts box|7318||17|412.95
- invoice_100.jpg line_items: expected Cotton cloth roll|5208|18|78.79|1418.22 / Steel bolts box|7318|5|467.35|2336.75 / A4 paper ream|4802|5|84.84|424.20, got Cotton cloth roll|5208|18|78.79|1418.22 / Steel bolts box|7318|5|467.35|2336.75 / Ad paper ream|4802|5|84.84|424.20
- invoice_105.jpg supplier_gstin: expected '09AAACM1000A1ZI', got 'O9QAAACM1000A1Z1'
- invoice_115.jpg line_items: expected Cotton cloth roll|5208|2|759.97|1519.94 / A4 paper ream|4802|12|349.23|4190.76 / Steel bolts box|7318|18|565.08|10171.44, got Cotton cloth roll|5208|2|759.97|1519.94 / Ad paper ream|4802|12|349.23|4190.76 / Steel bolts box|7318|18|565.08|10171.44
- invoice_120.jpg supplier_gstin: expected '09AAACM1000A1ZI', got 'OQMAAACM1000A1ZI'
- invoice_125.jpg supplier_gstin: expected '09AAACM1000A1ZI', got 'O9QAAACM1000A1Z1'
