import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
SAMPLE_CLIENTS = [("Asha Traders", "09AABCA1234F1Z"), ("Bharat Foods", "07AABCB5678K1Z"),
                  ("Chitra Textiles", "27AABCC9012M1Z")]


@contextmanager
def connect():
    connection = sqlite3.connect(DATA_DIR / "inbox.db")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialise():
    from app.gstin import check_digit

    (DATA_DIR / "files").mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript((Path(__file__).parent / "schema.sql").read_text())
        for name, stem in SAMPLE_CLIENTS:
            db.execute("INSERT OR IGNORE INTO clients(name, gstin) VALUES (?, ?)",
                       (name, stem + check_digit(stem)))
