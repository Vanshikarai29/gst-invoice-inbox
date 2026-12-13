"""Load the sample clients, staff logins and 150 sample invoices. Safe to run again."""
import json
import secrets
import shutil
import uuid

from app import auth, db
from app.main import save_invoice
from tools import generate

LOGINS = [("admin", [], True), ("asha", ["Asha Traders"], False), ("bharat", ["Bharat Foods"], False),
          ("chitra", ["Chitra Textiles"], False)]


def main():
    db.initialise()
    if not (generate.OUT / "ground_truth.json").exists():
        generate.main()
    lines = []
    with db.connect() as con:
        if not con.execute("SELECT 1 FROM users").fetchone():
            for username, clients, is_admin in LOGINS:
                password = secrets.token_urlsafe(9)
                auth.create_user(con, username, password, clients, is_admin)
                lines.append(f"{username}  {password}")
            (db.DATA_DIR / "sample-logins.txt").write_text("\n".join(lines) + "\n")
            print("Sample logins (also saved in data/sample-logins.txt):", *lines, sep="\n  ")
        if con.execute("SELECT 1 FROM documents").fetchone():
            return print("Sample invoices already loaded.")
        for row in json.loads((generate.OUT / "ground_truth.json").read_text()):
            kind = row["file"].rsplit(".", 1)[1]
            stored = f"{uuid.uuid4().hex}.{kind}"
            shutil.copy(generate.OUT / row["file"], db.DATA_DIR / "files" / stored)
            client = con.execute("SELECT id FROM clients WHERE name = ?", (row["client"],)).fetchone()
            document_id = con.execute(
                "INSERT INTO documents(client_id, filename, stored_name, status) VALUES (?, ?, ?, 'processing')",
                (client["id"], row["file"], stored)).lastrowid
            invoice = row["expected"]
            save_invoice(con, document_id, invoice, invoice["line_items"])
    print("Loaded 150 sample invoices. They use the generator's known values, so they need no Gemini key.")


if __name__ == "__main__":
    main()
