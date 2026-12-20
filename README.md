# GST invoice inbox

A multi-client inbox for a CA firm's purchase invoices. Staff upload PDFs and photos, the app reads the
fields, checks them against GST rules, shows doubtful invoices beside the original for review, and exports
approved invoices to CSV, a monthly purchase register and a Tally voucher file.

Out of scope: filing returns, sales invoices, e-invoicing. Not built: a watched folder and a client
management screen (clients are created in `app/db.py`).

**Privacy.** Invoice text is sent to Google's Gemini API to be read. Use a key and plan whose terms suit
client data; the free tier may use content to improve Google's products. The sample invoices are synthetic.

## Install
Needs Python 3.12 or newer. Tested on Windows with Python 3.13 and on Linux with Python 3.14.

1. Install Python 3.12 or newer and [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki)
   (Linux: `sudo apt-get install tesseract-ocr`; macOS: `brew install tesseract`).
2. In this folder run one command.
   Windows: `powershell -ExecutionPolicy Bypass -File .\setup.ps1`
   Linux/macOS: `sh setup.sh`
3. When asked, paste your Gemini key from Google AI Studio, or press Enter to skip it (the app then runs in offline mode, described below). The script creates the
   environment, installs the packages, loads the sample data, prints four logins with random passwords once
   (also saved in `data/sample-logins.txt`) and starts the app. Open http://127.0.0.1:8000.

Next time, start it again with the same command. It skips what is already done. To do the steps by hand: create
a virtual environment, `pip install -r requirements.txt`, copy `.env.example` to `.env` and add the key, run
`python -m tools.seed`, then `python -m uvicorn app.main:app --env-file .env`. On Windows, set `TESSERACT_CMD` in
`.env` if Tesseract is not on your PATH (the script does this for the default install folder).

**Sample data.** By default the 150 sample invoices are loaded from the generator's known values, so the install is
fast and needs no key. To send every sample file through the real upload path instead (text or OCR, extraction,
GSTIN repair, checks), add an option to the setup command: `powershell -ExecutionPolicy Bypass -File .\setup.ps1 -Pipeline`
or `sh setup.sh --pipeline`. With a Gemini key this calls Gemini 150 times (about ten minutes and some quota). Without
a key it uses the offline reader. Photos need Tesseract; any that cannot be read show as failed.

**Offline mode.** Without a Gemini key the app reads only the layout of the sample invoices, using a simple rule-based
reader, and says so on the home page. Any other invoice shows an error asking for a key. Real invoices need Gemini.

## Use
1. Sign in. `admin` sees every client; `asha`, `bharat` and `chitra` see only their own client.
2. Upload PDFs, JPGs or PNGs (up to 10 MB each, several at once). The home page counts invoices by status.
3. Open an invoice. The original is on the left, the fields on the right, and each failed check is explained.
   Edit any field and choose **Save changes and recheck**. Every edit is recorded under **Changes** with who made it.
4. When an invoice has no problems, choose **Approve invoice**. Editing an approved invoice removes the approval.
5. Export approved invoices for a client and month: invoices CSV, monthly register (month required) or Tally XML.

Checks: GSTIN format and check digit, buyer GSTIN against the client, state code, CGST plus SGST versus IGST,
line amounts, taxable value, round off, total, and duplicates (same supplier, number and April-March year).
After OCR, look-alike characters in a GSTIN (such as O and 0) are fixed only when the check digit confirms it;
the fix is logged as `ocr-repair` and flagged on the page. About 4% of GSTINs that were genuinely wrong could be
changed this way in a test, so always compare a flagged GSTIN with the original.

**Tally.** Create the ledgers Purchases, Input CGST, Input SGST, Input IGST and Round Off, and one ledger per
supplier named exactly as exported, before importing. The XML is checked by tests for structure and balanced
vouchers. It has not been imported into Tally.

## Staff and settings
Add staff with `python -m app.auth NAME --client "Client name"` (`--admin` for all clients). Five wrong passwords
lock a username for five minutes. `/health` reports whether the app is up.

## Tests and accuracy
`python -m pytest` runs the automated tests. `python -m tools.accuracy` measures field accuracy on the 150 samples with
Gemini; the latest result is in `docs/accuracy_report.md`. It was measured on synthetic invoices, and the OCR
settings were tuned on them, so real phone photos will be less accurate.

## Troubleshooting
- *Gemini is busy (HTTP 503) or over quota:* wait a minute and upload again.
- *Tesseract is not installed or TESSERACT_CMD is wrong:* install it, or set the full path in `.env`.
- *Lost the sample passwords:* delete the `data` folder and run `tools.seed` again.
- *Port 8000 in use:* add `--port 8001` to the start command.

## Uninstall
Stop the app and delete this folder, which holds the virtual environment, the database and uploaded files.

## Docker (not verified)
`docker compose up --build` is written to install, seed and start everything, but I could not verify it:
package downloads failed inside Docker builds in my test environment. The Python install above is the tested route.
