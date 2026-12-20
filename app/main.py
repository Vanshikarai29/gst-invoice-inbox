import logging
import os
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import auth, db, exports
from app.extract import ExtractionError, extract, read_document, repair_gstins
from app.rules import duplicate_key, validate

MAX_BYTES = 10 * 1024 * 1024
PAGE_SIZE = 25
TITLES = {404: "Not found", 409: "Not possible yet", 413: "File too large", 415: "File not supported",
          422: "Check the form"}
STATUSES = ["processing", "needs review", "passed checks", "approved", "failed"]
MEDIA = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}
KINDS = {b"%PDF-": "pdf", b"\xff\xd8\xff": "jpg", b"\x89PNG": "png"}
LABELS = [("supplier_name", "Supplier name"), ("supplier_gstin", "Supplier GSTIN"),
          ("buyer_gstin", "Buyer GSTIN"), ("invoice_number", "Invoice number"),
          ("invoice_date", "Invoice date (YYYY-MM-DD)"), ("place_of_supply", "Place of supply (state code)"),
          ("taxable_value", "Taxable value"), ("cgst", "CGST"), ("sgst", "SGST"), ("igst", "IGST"),
          ("round_off", "Round off"), ("total", "Total")]
INVOICE_COLUMNS = [name for name, _ in LABELS]
LINE_FIELDS = ("description", "hsn", "quantity", "rate", "amount")
log = logging.getLogger("uvicorn.error")
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


@asynccontextmanager
async def lifespan(_app):
    db.initialise()
    yield


app = FastAPI(title="GST invoice inbox", lifespan=lifespan)


class LoginRequired(Exception):
    pass


@app.exception_handler(LoginRequired)
def send_to_login(_request, _exc):
    return RedirectResponse("/login", status_code=303)


def error_page(request: Request, status: int, message: str):
    return templates.TemplateResponse(request, "error.html", {
        "title": TITLES.get(status, "Something went wrong"), "message": message}, status_code=status)


@app.exception_handler(StarletteHTTPException)
def show_http_error(request: Request, exc: StarletteHTTPException):
    return error_page(request, exc.status_code, str(exc.detail))


@app.exception_handler(RequestValidationError)
def show_form_error(request: Request, _exc: RequestValidationError):
    if request.url.path.endswith("register.csv"):
        return error_page(request, 422, "Choose a month for the monthly purchase register.")
    return error_page(request, 422, "Some information was missing or not valid. Go back and check the form.")


@app.exception_handler(Exception)
def show_unexpected_error(request: Request, exc: Exception):
    log.exception("Unexpected error on %s", request.url.path)
    return error_page(request, 500, "The app hit an unexpected problem. Try again, and tell your administrator if it repeats.")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


def current_user(request: Request) -> dict:
    with db.connect() as con:
        row = auth.user_for_token(con, request.cookies.get("session", ""))
        if not row:
            raise LoginRequired()
        return {"username": row["username"], "clients": auth.allowed_client_ids(con, row)}


def marks(ids) -> str:
    return ", ".join("?" * len(ids))


def own_document(con, user, document_id: int):
    """Another client's document looks exactly like one that does not exist."""
    row = con.execute(f"SELECT * FROM documents WHERE id = ? AND client_id IN ({marks(user['clients'])})",
                      (document_id, *user["clients"])).fetchone()
    if not row:
        raise HTTPException(404, "Document not found.")
    return row


@app.get("/health")
def health():
    with db.connect() as con:
        con.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"error": ""})


@app.post("/login")
def login(request: Request, username: str = Form(max_length=60), password: str = Form(max_length=200)):
    with db.connect() as con:
        token = auth.login(con, username, password)
    if not token:
        log.warning("Failed sign-in for %r", username)
        return templates.TemplateResponse(request, "login.html", {
            "error": "Wrong username or password, or too many attempts. Wait five minutes and try again."},
            status_code=401)
    log.info("%s signed in", username.strip().lower())
    response = RedirectResponse("/", status_code=303)
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie("session", token, max_age=auth.SESSION_SECONDS, httponly=True,
                        samesite="lax", secure=secure)
    return response


@app.post("/logout")
def logout(request: Request):
    with db.connect() as con:
        auth.logout(con, request.cookies.get("session", ""))
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie("session")
    return response


@app.get("/")
def home(request: Request, page: int = 1, status: str = "", user=Depends(current_user)):
    ids, page = user["clients"], max(page, 1)
    where, params = f"d.client_id IN ({marks(ids)})", list(ids)
    if status in STATUSES:
        where, params = where + " AND d.status = ?", params + [status]
    with db.connect() as con:
        clients = con.execute(f"SELECT * FROM clients WHERE id IN ({marks(ids)}) ORDER BY name", ids).fetchall()
        total = con.execute(f"SELECT COUNT(*) FROM documents d WHERE {where}", params).fetchone()[0]
        documents = con.execute(
            f"SELECT d.*, c.name AS client FROM documents d JOIN clients c ON c.id = d.client_id "
            f"WHERE {where} ORDER BY d.id DESC LIMIT ? OFFSET ?", (*params, PAGE_SIZE, (page - 1) * PAGE_SIZE)).fetchall()
        counts = {r[0]: r[1] for r in con.execute(
            f"SELECT status, COUNT(*) FROM documents d WHERE d.client_id IN ({marks(ids)}) GROUP BY status", ids)}
    return templates.TemplateResponse(request, "home.html", {
        "user": user, "clients": clients, "documents": documents, "counts": counts, "statuses": STATUSES,
        "offline": not os.getenv("GEMINI_API_KEY"),
        "status": status if status in STATUSES else "", "page": page, "total": total,
        "pages": max(-(-total // PAGE_SIZE), 1)})


@app.post("/upload")
def upload(files: list[UploadFile], client_id: int = Form(), user=Depends(current_user)):
    if client_id not in user["clients"]:
        raise HTTPException(404, "Client not found.")
    prepared = []
    for file in files:
        name = (file.filename or "upload")[:200]
        content = file.file.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise HTTPException(413, f"{name} is larger than 10 MB.")
        kind = next((k for magic, k in KINDS.items() if content.startswith(magic)), None)
        if not kind:
            raise HTTPException(415, f"{name} is not a PDF, JPG or PNG file.")
        prepared.append((name, content, kind))
    for name, content, kind in prepared:
        stored_name = f"{uuid.uuid4().hex}.{kind}"
        (db.DATA_DIR / "files" / stored_name).write_bytes(content)
        with db.connect() as con:
            document_id = con.execute(
                "INSERT INTO documents(client_id, filename, stored_name, status) VALUES (?, ?, ?, 'processing')",
                (client_id, name, stored_name)).lastrowid
        log.info("%s uploaded document %s", user["username"], document_id)
        process(document_id, content)
    return RedirectResponse(f"/documents/{document_id}" if len(prepared) == 1 else "/", status_code=303)


def process(document_id: int, content: bytes):
    try:
        text, ocr_used = read_document(content)
        invoice = extract(text)
        repairs = repair_gstins(invoice) if ocr_used else []
    except ExtractionError as exc:
        log.warning("Document %s failed: %s", document_id, exc)
        with db.connect() as con:
            con.execute("UPDATE documents SET status = 'failed', error = ? WHERE id = ?", (str(exc), document_id))
        return
    with db.connect() as con:
        invoice_id = save_invoice(con, document_id, invoice.model_dump(exclude={"line_items"}),
                                  [i.model_dump() for i in invoice.line_items])
        for field, old, new in repairs:
            audit(con, invoice_id, "ocr-repair", field, old, new)


def save_invoice(con, document_id: int, fields: dict, items: list[dict]):
    invoice_id = con.execute(
        f"INSERT INTO invoices(document_id, {', '.join(INVOICE_COLUMNS)}) VALUES (?{', ?' * len(INVOICE_COLUMNS)})",
        (document_id, *(fields[c] for c in INVOICE_COLUMNS))).lastrowid
    for item in items:
        con.execute("INSERT INTO line_items(invoice_id, description, hsn, quantity, rate, amount) "
                    "VALUES (?, ?, ?, ?, ?, ?)", (invoice_id, *(item[f] for f in LINE_FIELDS)))
    check(con, document_id, invoice_id, fields, items)
    return invoice_id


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
def show(request: Request, document_id: int, user=Depends(current_user)):
    with db.connect() as con:
        document = own_document(con, user, document_id)
        invoice = con.execute("SELECT * FROM invoices WHERE document_id = ?", (document_id,)).fetchone()
        items = con.execute("SELECT * FROM line_items WHERE invoice_id = ?",
                            (invoice["id"],)).fetchall() if invoice else []
        problems = con.execute("SELECT message FROM validation_results WHERE invoice_id = ?",
                               (invoice["id"],)).fetchall() if invoice else []
        audit_rows = con.execute("SELECT * FROM audit_log WHERE invoice_id = ? ORDER BY id DESC LIMIT 30",
                                 (invoice["id"],)).fetchall() if invoice else []
    return templates.TemplateResponse(request, "document.html", {
        "user": user, "document": document, "invoice": invoice, "items": items, "problems": problems,
        "audit": audit_rows, "labels": LABELS})


@app.get("/documents/{document_id}/file")
def original(document_id: int, user=Depends(current_user)):
    with db.connect() as con:
        row = own_document(con, user, document_id)
    kind = row["stored_name"].rsplit(".", 1)[1]
    return FileResponse(db.DATA_DIR / "files" / row["stored_name"], media_type=MEDIA[kind],
                        headers={"Content-Disposition": "inline"})


def clip(value) -> str:
    return str(value or "").strip()[:200]


def audit(con, invoice_id: int, username: str, field: str, old, new: str):
    if (old or "") != new:
        con.execute("INSERT INTO audit_log(invoice_id, username, field, old_value, new_value) "
                    "VALUES (?, ?, ?, ?, ?)", (invoice_id, username, field, old, new))


@app.post("/documents/{document_id}/edit")
async def edit(request: Request, document_id: int, user=Depends(current_user)):
    form = await request.form()
    who = user["username"]
    with db.connect() as con:
        own_document(con, user, document_id)
        invoice = con.execute("SELECT * FROM invoices WHERE document_id = ?", (document_id,)).fetchone()
        if not invoice:
            raise HTTPException(404, "This document has no extracted invoice to edit.")
        fields = {name: clip(form.get(name, invoice[name])) for name in INVOICE_COLUMNS}
        for name, value in fields.items():
            audit(con, invoice["id"], who, name, invoice[name], value)
        con.execute(f"UPDATE invoices SET {', '.join(f'{n} = ?' for n in fields)} WHERE id = ?",
                    (*fields.values(), invoice["id"]))
        items = []
        for number, row in enumerate(con.execute(
                "SELECT * FROM line_items WHERE invoice_id = ? ORDER BY id", (invoice["id"],)).fetchall(), 1):
            item = {f: clip(form.get(f"line{row['id']}_{f}", row[f])) for f in LINE_FIELDS}
            for name, value in item.items():
                audit(con, invoice["id"], who, f"line {number} {name}", row[name], value)
            con.execute(f"UPDATE line_items SET {', '.join(f'{n} = ?' for n in item)} WHERE id = ?",
                        (*item.values(), row["id"]))
            items.append(item)
        check(con, document_id, invoice["id"], fields, items)
    return RedirectResponse(f"/documents/{document_id}", status_code=303)


@app.post("/documents/{document_id}/approve")
def approve(document_id: int, user=Depends(current_user)):
    with db.connect() as con:
        document = own_document(con, user, document_id)
        invoice = con.execute("SELECT id FROM invoices WHERE document_id = ?", (document_id,)).fetchone()
        if document["status"] != "passed checks" or not invoice:
            raise HTTPException(409, "Only invoices that passed every check can be approved.")
        audit(con, invoice["id"], user["username"], "status", "passed checks", "approved")
        con.execute("UPDATE documents SET status = 'approved' WHERE id = ?", (document_id,))
    return RedirectResponse(f"/documents/{document_id}", status_code=303)


def approved_invoices(con, user, client_id: int, month: str):
    if client_id not in user["clients"]:
        raise HTTPException(404, "Client not found.")
    if month and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(422, "Month must look like 2026-07.")
    client = con.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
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
def export_csv(client_id: int, month: str = "", user=Depends(current_user)):
    with db.connect() as con:
        client, rows = approved_invoices(con, user, client_id, month)
    return download(exports.invoices_csv(rows), "text/csv", client, "invoices", month, "csv")


@app.get("/export/register.csv")
def export_register(client_id: int, month: str, user=Depends(current_user)):
    with db.connect() as con:
        client, rows = approved_invoices(con, user, client_id, month)
    return download(exports.register_csv(rows), "text/csv", client, "purchase-register", month, "csv")


@app.get("/export/tally.xml")
def export_tally(client_id: int, month: str = "", user=Depends(current_user)):
    with db.connect() as con:
        client, rows = approved_invoices(con, user, client_id, month)
    return download(exports.tally_xml(rows, client["name"]), "application/xml", client, "tally", month, "xml")
