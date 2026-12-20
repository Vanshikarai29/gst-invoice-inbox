"""Load the sample clients, staff logins and 150 sample invoices. Safe to run again.

Default: invoices are loaded from the generator's known values (fast, needs nothing).
--pipeline: every sample file goes through the real upload path (text or OCR, extraction, repair, checks).
That uses Gemini when GEMINI_API_KEY is set, and the offline reader otherwise.
"""
import argparse
import json
import secrets
import shutil
import uuid

from app import auth, db
from app.main import process, save_invoice
from tools import generate

LOGINS = [("admin", [], True), ("asha", ["Asha Traders"], False), ("bharat", ["Bharat Foods"], False),
          ("chitra", ["Chitra Textiles"], False)]


def create_logins():
    with db.connect() as con:
        if con.execute("SELECT 1 FROM users").fetchone():
            return
        lines = []
        for username, clients, is_admin in LOGINS:
            password = secrets.token_urlsafe(9)
            auth.create_user(con, username, password, clients, is_admin)
            lines.append(f"{username}  {password}")
    (db.DATA_DIR / "sample-logins.txt").write_text("\n".join(lines) + "\n")
    print("Sample logins (also saved in data/sample-logins.txt):", *lines, sep="\n  ")


def add_document(con, row):
    kind = row["file"].rsplit(".", 1)[1]
    stored = f"{uuid.uuid4().hex}.{kind}"
    shutil.copy(generate.OUT / row["file"], db.DATA_DIR / "files" / stored)
    client = con.execute("SELECT id FROM clients WHERE name = ?", (row["client"],)).fetchone()
    return con.execute("INSERT INTO documents(client_id, filename, stored_name, status) VALUES (?, ?, ?, 'processing')",
                       (client["id"], row["file"], stored)).lastrowid


def main(pipeline: bool = False, limit: int = 150):
    db.initialise()
    if not (generate.OUT / "ground_truth.json").exists():
        generate.main()
    create_logins()
    rows = json.loads((generate.OUT / "ground_truth.json").read_text())[:limit]
    with db.connect() as con:
        if con.execute("SELECT 1 FROM documents").fetchone():
            return print("Sample invoices already loaded.")
    if not pipeline:
        with db.connect() as con:
            for row in rows:
                invoice = row["expected"]
                save_invoice(con, add_document(con, row), invoice, invoice["line_items"])
        return print(f"Loaded {len(rows)} sample invoices from the generator's known values (no extraction).")
    for number, row in enumerate(rows, 1):
        with db.connect() as con:
            document_id = add_document(con, row)
        process(document_id, (generate.OUT / row["file"]).read_bytes())
        if number % 10 == 0:
            print(f"  processed {number} of {len(rows)}")
    print(f"Sent {len(rows)} sample invoices through the real upload path. Photos need Tesseract; "
          "any that could not be read show as failed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--pipeline", action="store_true", help="read every sample through the real upload path")
    main(parser.parse_args().pipeline)
