import random

import pytest
from fastapi.testclient import TestClient

from app import auth, db, main
from tools.generate import make_invoice


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    auth._failures.clear()  # one test locks a username out; start every test unlocked
    db.initialise()
    with db.connect() as con:
        auth.create_user(con, "asha", "asha-password", ["Asha Traders"])
        auth.create_user(con, "bharat", "bharat-password", ["Bharat Foods"])
        auth.create_user(con, "boss", "boss-password", [], is_admin=True)
        client = con.execute("SELECT id FROM clients WHERE name = 'Asha Traders'").fetchone()["id"]
        document = con.execute("INSERT INTO documents(client_id, filename, stored_name, status) "
                               "VALUES (?, 'a.pdf', 'a.pdf', 'processing')", (client,)).lastrowid
        invoice = make_invoice(0, random.Random(1))
        main.save_invoice(con, document, invoice, invoice["line_items"])
    return TestClient(main.app, follow_redirects=False), client, document


def sign_in(client, name):
    reply = client.post("/login", data={"username": name, "password": f"{name}-password"})
    assert reply.status_code == 303


def test_passwords_are_salted_and_checked():
    first, second = auth.hash_password("correct horse"), auth.hash_password("correct horse")
    assert first != second and auth.verify_password("correct horse", first)
    assert not auth.verify_password("wrong", first) and not auth.verify_password("x", "garbage")


def test_pages_need_a_login(setup):
    client, _, document = setup
    with client:
        assert client.get(f"/documents/{document}").status_code == 303
        assert client.get("/").status_code == 303
        assert client.get("/health").status_code == 200


def test_staff_cannot_see_another_clients_invoices(setup):
    client, asha, document = setup
    with client:
        sign_in(client, "bharat")
        assert client.get(f"/documents/{document}").status_code == 404
        assert client.get(f"/documents/{document}/file").status_code == 404
        assert client.post(f"/documents/{document}/approve").status_code == 404
        assert client.post(f"/documents/{document}/edit", data={"total": "1"}).status_code == 404
        assert client.get(f"/export/invoices.csv?client_id={asha}").status_code == 404
        assert "a.pdf" not in client.get("/").text


def test_own_staff_and_admin_can_open_it(setup):
    client, _, document = setup
    with client:
        sign_in(client, "asha")
        assert client.get(f"/documents/{document}").status_code == 200
        assert "a.pdf" in client.get("/").text
    with TestClient(main.app, follow_redirects=False) as other:
        sign_in(other, "boss")
        assert other.get(f"/documents/{document}").status_code == 200


def test_edits_record_who_made_them(setup):
    client, _, document = setup
    with client:
        sign_in(client, "asha")
        client.post(f"/documents/{document}/edit", data={"supplier_name": "Changed Name"})
    with db.connect() as con:
        row = con.execute("SELECT username, field FROM audit_log").fetchone()
    assert (row["username"], row["field"]) == ("asha", "supplier_name")


def test_wrong_password_and_lockout(setup):
    client, _, _ = setup
    with client:
        for _ in range(5):
            assert client.post("/login", data={"username": "asha", "password": "bad"}).status_code == 401
        assert client.post("/login", data={"username": "asha", "password": "asha-password"}).status_code == 401


def test_rejects_fake_and_oversized_files(setup):
    client, asha, _ = setup
    with client:
        sign_in(client, "asha")
        fake = client.post("/upload", data={"client_id": asha}, files={"files": ("x.pdf", b"not a pdf")})
        assert fake.status_code == 415
        big = client.post("/upload", data={"client_id": asha},
                          files={"files": ("x.pdf", b"%PDF-" + b"0" * (main.MAX_BYTES + 1))})
        assert big.status_code == 413


def test_errors_are_readable_pages(setup):
    client, asha, _ = setup
    with client:
        sign_in(client, "asha")
        missing = client.get("/documents/9999")
        assert missing.status_code == 404 and "text/html" in missing.headers["content-type"]
        assert "Document not found." in missing.text
        fake = client.post("/upload", data={"client_id": asha}, files={"files": ("x.pdf", b"not a pdf")})
        assert "not a PDF, JPG or PNG file" in fake.text
        assert "Choose a month" in client.get(f"/export/register.csv?client_id={asha}").text


def test_list_filters_and_pages(setup):
    client, _, _ = setup
    with client:
        sign_in(client, "asha")
        assert "a.pdf" in client.get("/?status=passed%20checks").text or "a.pdf" in client.get("/?status=needs%20review").text
        assert "No invoices with this status." in client.get("/?status=approved").text
        assert client.get("/?page=99").status_code == 200
        assert client.get("/?status=nonsense").status_code == 200
