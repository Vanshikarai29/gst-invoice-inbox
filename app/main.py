import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app import db
from app.extract import ExtractionError, document_text, extract
from app.rules import duplicate_key, validate

MAX_BYTES = 10 * 1024 * 1024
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
    return templates.TemplateResponse(request, "home.html", {"clients": clients, "documents": documents})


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
    return templates.TemplateResponse(request, "document.html", {
        "document": document, "invoice": invoice, "items": items, "problems": problems})
