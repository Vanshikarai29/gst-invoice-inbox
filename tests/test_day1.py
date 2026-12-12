import json

from app.extract import document_text
from app.gstin import is_valid
from tools import generate


def test_samples_carry_the_planted_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(generate, "OUT", tmp_path)
    generate.main()
    truth = json.loads((tmp_path / "ground_truth.json").read_text())
    assert len(truth) == 150
    for row in truth:
        invoice = row["expected"]
        assert is_valid(invoice["supplier_gstin"]) == (row["planted_error"] != "bad_checksum")
    first = truth[0]
    assert first["expected"]["invoice_number"] in document_text((tmp_path / first["file"]).read_bytes())
