from app import db
from tools import seed


def test_samples_can_go_through_the_real_upload_path_without_a_key(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    seed.main(pipeline=True, limit=4)
    with db.connect() as con:
        rows = con.execute("SELECT status FROM documents").fetchall()
    assert len(rows) == 4
    assert all(row["status"] != "processing" for row in rows)
