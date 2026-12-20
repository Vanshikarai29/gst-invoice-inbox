# Changelog

## 0.1.1 - 2026-12-20
- Offline mode: without a Gemini key the app reads the sample invoice layout with a rule-based reader and shows a notice.
- `--pipeline` option (and `-Pipeline` for setup.ps1) sends all 150 samples through the real upload path.
- The accuracy tool now refuses to run without a Gemini key, since it measures Gemini.
- README states the Python requirement (3.12 or newer) separately from the versions it was tested on.

## 0.1.0 - 2026-12-17
- Upload PDFs, JPGs and PNGs, several at once, with checks on file type (by content) and size (10 MB).
- Text PDFs are read directly. Scans and photos use Tesseract, trying small rotations, and Gemini structures the fields.
- GST checks with plain messages, and duplicate detection within a client and financial year.
- Review screen with the original beside editable fields, recheck, approval and an audit log of every edit.
- Exports for approved invoices: invoices CSV, monthly purchase register and Tally Purchase vouchers.
- Staff logins, per-client access, lockout after repeated wrong passwords, status dashboard and `/health`.
- Look-alike characters in GSTINs read by OCR are fixed only when the check digit confirms it. Each fix is logged as `ocr-repair` and flagged on the page.
- Readable error pages, status filters and paging on the invoice list.
- One-command setup scripts for Windows (`setup.ps1`) and Linux or macOS (`setup.sh`).
- Sample data: three clients, four logins and 150 synthetic invoices with planted errors.
- Automated tests and an extraction accuracy tool, with reports in `docs/`.

Known limits: the Docker setup is not verified, the Tally file has not been imported into Tally, and accuracy was measured on synthetic invoices only.
