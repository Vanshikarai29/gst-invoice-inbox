# GST invoice inbox (Day 2)

Upload a PDF, JPG or PNG for a client, see the extracted fields and any failed GST checks.
Not built yet: review editing, exports and logins. Use synthetic invoices only.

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
