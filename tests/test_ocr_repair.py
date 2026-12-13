import json

from app.gstin import is_valid, repair


def test_look_alike_characters_are_fixed_when_the_check_digit_agrees():
    assert repair("O7AAACK1001A1ZN") == "07AAACK1001A1ZN"
    assert repair("27AABCC9012M12K") == "27AABCC9012M1ZK"
    assert repair("O9AABCA1234F1Z7") == "09AABCA1234F1Z7"
    assert repair("27AAACS 1002A1ZC") == "27AAACS1002A1ZC"
    assert repair("O9AAACM1000A1ZI") == "09AAACM1000A1ZI"  # one swap beats the ambiguous 1/I choices
    assert repair("OQAAACM1000A1ZI") == "09AAACM1000A1ZI"


def test_valid_and_unfixable_values_are_left_alone():
    assert repair("07AAACK1001A1ZN") == "07AAACK1001A1ZN"
    assert repair("27TAAACS1002A1ZC") == "27TAAACS1002A1ZC"  # extra character: a person decides
    assert repair("") == "" and repair("short") == "short"


def test_planted_checksum_errors_are_never_repaired(tmp_path, monkeypatch):
    from tools import generate
    monkeypatch.setattr(generate, "OUT", tmp_path)
    generate.main()
    rows = json.loads((tmp_path / "ground_truth.json").read_text())
    bad = [r["expected"]["supplier_gstin"] for r in rows if r["planted_error"] == "bad_checksum"]
    assert bad and all(repair(g) == g and not is_valid(g) for g in bad)
