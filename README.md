# GST invoice inbox (Day 3)

Upload invoices (PDF, JPG, PNG), review them beside the original, approve, then export.
Not built yet: logins and per-client access.

## Run
1. Install Docker Desktop.
2. Copy `.env.example` to `.env` and add a key from Google AI Studio.
3. `docker compose up --build -d`
4. `docker compose exec app python -m tools.generate`
5. Open http://localhost:8000 and upload `samples/invoice_001.pdf`.

Without Docker on Windows: install Tesseract, set `TESSERACT_CMD` in `.env` to the full path of
`tesseract.exe`, install `requirements.txt` in a virtual environment and run
`python -m uvicorn app.main:app --env-file .env`.

Tests: `docker compose exec app python -m pytest`

## Review and export
Open an invoice to see the original beside its fields. Edit any field and choose **Save changes and recheck**;
every change is written to the audit log. Only invoices that pass every check can be approved.
Exports on the home page contain approved invoices only: invoices CSV, monthly purchase register (month
required) and a Tally Purchase voucher file. In Tally, create the ledgers Purchases, Input CGST, Input SGST,
Input IGST and Round Off, plus one ledger per supplier named exactly as in the export, before importing.
