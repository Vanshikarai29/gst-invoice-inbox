import logging
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from app import db, exports
from app.extract import ExtractionError, document_text, extract
from app.rules import duplicate_key, validate

MAX_BYTES = 10 * 1024 * 1024
STAFF = "staff"  # Replaced by the signed-in user's name when logins are added.
STATUSES = ["processing", "needs review", "passed checks", "approved", "failed"]
MEDIA = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}
LABELS = [("supplier_name", "Supplier name"), ("supplier_gstin", "Supplier GSTIN"),
          ("buyer_gstin", "Buyer GSTIN"), ("invoice_number", "Invoice number"),
          ("invoice_date", "Invoice date (YYYY-MM-DD)"), ("place_of_supply", "Place of supply (state code)"),
          ("taxable_value", "Taxable value"), ("cgst", "CGST"), ("sgst", "SGST"), ("igst", "IGST"),
          ("round_off", "Round off"), ("total", "Total")]
LINE_FIELDS = ("description", "hsn", "quantity", "rate", "amount")
log = logging.getLogger("uvicorn.error")
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


@asynccontextmanager
async def lifespan(_app):
    db.initialise()
    yield


app = FastAPI(title="GST invoice inbox", lifespan=lifespan)


@app.get("/")
def home(request: Request):
    with db.connect() as con:
        clients = con.execute("SELECT * FROM clients ORDER BY name").fetchall()
        documents = con.execute(
            "SELECT d.*, c.name AS client FROM documents d JOIN clients c ON c.id = d.client_id "
            "ORDER BY d.id DESC LIMIT 50").fetchall()
        counts = {r[0]: r[1] for r in con.execute("SELECT status, COUNT(*) FROM documents GROUP BY status")}
    return templates.TemplateResponse(request, "home.html", {
        "clients": clients, "documents": documents, "counts": counts, "statuses": STATUSES})


@app.post("/upload")
def upload(file: UploadFile, client_id: int = Form()):
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "The file is larger than 10 MB.")
    kinds = {b"%PDF-": "pdf", b"\xff\xd8\xff": "jpg", b"\x89PNG": "png"}
    kind = next((name for magic, name in kinds.items() if content.startswith(magic)), None)
    if not kind:
        raise HTTPException(415, "Upload a PDF, JPG or PNG file.")
    stored_name = f"{uuid.uuid4().hex}.{kind}"
    with db.connect() as con:
        if not con.execute("SELECT 1 FROM clients WHERE id = ?", (client_id,)).fetchone():
            raise HTTPException(404, "Client not found.")
        (db.DATA_DIR / "files" / stored_name).write_bytes(content)
        document_id = con.execute(
            "INSERT INTO documents(client_id, filename, stored_name, status) VALUES (?, ?, ?, 'processing')",
            (client_id, file.filename, stored_name)).lastrowid
    process(document_id, content)
    return RedirectResponse(f"/documents/{document_id}", status_code=303)


def process(document_id: int, content: bytes):
    try:
        invoice = extract(document_text(content))
    except ExtractionError as exc:
        log.warning("Document %s failed: %s", document_id, exc)
        with db.connect() as con:
            con.execute("UPDATE documents SET status = 'failed', error = ? WHERE id = ?",
                        (str(exc), document_id))
        return
    fields = invoice.model_dump(exclude={"line_items"})
    with db.connect() as con:
        invoice_id = con.execute(
            f"INSERT INTO invoices(document_id, {', '.join(fields)}) VALUES (?{', ?' * len(fields)})",
            (document_id, *fields.values())).lastrowid
        for item in invoice.line_items:
            con.execute("INSERT INTO line_items(invoice_id, description, hsn, quantity, rate, amount) "
                        "VALUES (?, ?, ?, ?, ?, ?)", (invoice_id, *item.model_dump().values()))
        check(con, document_id, invoice_id, fields, [i.model_dump() for i in invoice.line_items])


def check(con, document_id: int, invoice_id: int, fields: dict, items: list[dict]):
    con.execute("DELETE FROM validation_results WHERE invoice_id = ?", (invoice_id,))
    client = con.execute("SELECT c.id, c.gstin FROM clients c JOIN documents d ON d.client_id = c.id "
                         "WHERE d.id = ?", (document_id,)).fetchone()
    problems = validate(fields, items, client["gstin"])
    key = duplicate_key(fields["supplier_gstin"], fields["invoice_number"], fields["invoice_date"])
    earlier = con.execute(
        "SELECT i.*, d.filename FROM invoices i JOIN documents d ON d.id = i.document_id "
        "WHERE d.client_id = ? AND i.id < ?", (client["id"], invoice_id))
    for row in earlier:
        if key and key == duplicate_key(row["supplier_gstin"], row["invoice_number"], row["invoice_date"]):
            problems.append(("duplicate", f"Duplicate of {row['filename']}: same supplier, "
                             "invoice number and financial year."))
            break
    con.executemany("INSERT INTO validation_results(invoice_id, rule, message) VALUES (?, ?, ?)",
                    [(invoice_id, *problem) for problem in problems])
    con.execute("UPDATE documents SET status = ? WHERE id = ?",
                ("needs review" if problems else "passed checks", document_id))


@app.get("/documents/{document_id}")
def show(request: Request, document_id: int):
    with db.connect() as con:
        document = con.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
        if not document:
            raise HTTPException(404, "Document not found.")
        invoice = con.execute("SELECT * FROM invoices WHERE document_id = ?", (document_id,)).fetchone()
        items = con.execute("SELECT * FROM line_items WHERE invoice_id = ?",
                            (invoice["id"],)).fetchall() if invoice else []
        problems = con.execute("SELECT message FROM validation_results WHERE invoice_id = ?",
                               (invoice["id"],)).fetchall() if invoice else []
        audit = con.execute("SELECT * FROM audit_log WHERE invoice_id = ? ORDER BY id DESC LIMIT 30",
                            (invoice["id"],)).fetchall() if invoice else []
    return templates.TemplateResponse(request, "document.html", {
        "document": document, "invoice": invoice, "items": items, "problems": problems,
        "audit": audit, "labels": LABELS})


@app.get("/documents/{document_id}/file")
def original(document_id: int):
    with db.connect() as con:
        row = con.execute("SELECT stored_name FROM documents WHERE id = ?", (document_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Document not found.")
    kind = row["stored_name"].rsplit(".", 1)[1]
    return FileResponse(db.DATA_DIR / "files" / row["stored_name"], media_type=MEDIA[kind],
                        headers={"X-Content-Type-Options": "nosniff", "Content-Disposition": "inline"})


def clip(value) -> str:
    return str(value or "").strip()[:200]


def audit(con, invoice_id: int, field: str, old, new: str):
    if (old or "") != new:
        con.execute("INSERT INTO audit_log(invoice_id, username, field, old_value, new_value) "
                    "VALUES (?, ?, ?, ?, ?)", (invoice_id, STAFF, field, old, new))


@app.post("/documents/{document_id}/edit")
async def edit(request: Request, document_id: int):
    form = await request.form()
    with db.connect() as con:
        invoice = con.execute("SELECT * FROM invoices WHERE document_id = ?", (document_id,)).fetchone()
        if not invoice:
            raise HTTPException(404, "This document has no extracted invoice to edit.")
        fields = {name: clip(form.get(name, invoice[name])) for name, _ in LABELS}
        for name, value in fields.items():
            audit(con, invoice["id"], name, invoice[name], value)
        con.execute(f"UPDATE invoices SET {', '.join(f'{n} = ?' for n in fields)} WHERE id = ?",
                    (*fields.values(), invoice["id"]))
        items = []
        for number, row in enumerate(con.execute(
                "SELECT * FROM line_items WHERE invoice_id = ? ORDER BY id", (invoice["id"],)).fetchall(), 1):
            item = {f: clip(form.get(f"line{row['id']}_{f}", row[f])) for f in LINE_FIELDS}
            for name, value in item.items():
                audit(con, invoice["id"], f"line {number} {name}", row[name], value)
            con.execute(f"UPDATE line_items SET {', '.join(f'{n} = ?' for n in item)} WHERE id = ?",
                        (*item.values(), row["id"]))
            items.append(item)
        check(con, document_id, invoice["id"], fields, items)
    return RedirectResponse(f"/documents/{document_id}", status_code=303)


@app.post("/documents/{document_id}/approve")
def approve(document_id: int):
    with db.connect() as con:
        row = con.execute("SELECT d.status, i.id AS invoice_id FROM documents d "
                          "JOIN invoices i ON i.document_id = d.id WHERE d.id = ?", (document_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Document not found.")
        if row["status"] != "passed checks":
            raise HTTPException(409, "Only invoices that passed every check can be approved.")
        audit(con, row["invoice_id"], "status", "passed checks", "approved")
        con.execute("UPDATE documents SET status = 'approved' WHERE id = ?", (document_id,))
    return RedirectResponse(f"/documents/{document_id}", status_code=303)


def approved_invoices(con, client_id: int, month: str):
    if month and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(422, "Month must look like 2026-07.")
    client = con.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
    if not client:
        raise HTTPException(404, "Client not found.")
    rows = con.execute(
        "SELECT i.* FROM invoices i JOIN documents d ON d.id = i.document_id "
        "WHERE d.client_id = ? AND d.status = 'approved' AND i.invoice_date LIKE ? "
        "ORDER BY i.invoice_date, i.id", (client_id, f"{month}-%" if month else "%")).fetchall()
    return client, rows


def download(content: str, media_type: str, client, kind: str, month: str, extension: str):
    slug = re.sub(r"[^a-z0-9]+", "-", client["name"].lower()).strip("-")
    name = f"{slug}-{kind}{'-' + month if month else ''}.{extension}"
    return Response(content, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/export/invoices.csv")
def export_csv(client_id: int, month: str = ""):
    with db.connect() as con:
        client, rows = approved_invoices(con, client_id, month)
    return download(exports.invoices_csv(rows), "text/csv", client, "invoices", month, "csv")


@app.get("/export/register.csv")
def export_register(client_id: int, month: str):
    with db.connect() as con:
        client, rows = approved_invoices(con, client_id, month)
    return download(exports.register_csv(rows), "text/csv", client, "purchase-register", month, "csv")


@app.get("/export/tally.xml")
def export_tally(client_id: int, month: str = ""):
    with db.connect() as con:
        client, rows = approved_invoices(con, client_id, month)
    return download(exports.tally_xml(rows, client["name"]), "application/xml", client, "tally", month, "xml")
