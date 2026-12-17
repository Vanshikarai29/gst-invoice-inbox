# Changelog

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
