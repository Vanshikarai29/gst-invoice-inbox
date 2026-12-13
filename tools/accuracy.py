"""Measure field-level extraction accuracy against the generator's known values.
Usage: python -m tools.accuracy [--limit N] [--delay SECONDS]"""
import argparse
import json
import time
from decimal import Decimal, InvalidOperation

from app.extract import ExtractionError, document_text, extract
from app.main import INVOICE_COLUMNS
from tools import generate

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def same(expected: str, actual: str) -> bool:
    try:
        return Decimal(expected or "0") == Decimal(actual or "0")
    except InvalidOperation:
        return expected.strip().upper() == actual.strip().upper()


def lines_match(expected: list[dict], actual: list[dict]) -> bool:
    return len(expected) == len(actual) and all(
        same(e[f], a[f]) for e, a in zip(expected, actual) for f in ("description", "hsn", "quantity", "rate", "amount"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=150)
    parser.add_argument("--delay", type=float, default=1.0)
    args = parser.parse_args()
    rows = json.loads((generate.OUT / "ground_truth.json").read_text())[:args.limit]
    right = dict.fromkeys(INVOICE_COLUMNS + ["line_items"], 0)
    failed, misses = 0, []
    for row in rows:
        try:
            got = extract(document_text((generate.OUT / row["file"]).read_bytes())).model_dump()
        except ExtractionError as exc:
            failed += 1
            misses.append(f"{row['file']}: not extracted ({exc})")
            continue
        finally:
            time.sleep(args.delay)
        for field in INVOICE_COLUMNS:
            if same(row["expected"][field], got[field]):
                right[field] += 1
            else:
                misses.append(f"{row['file']} {field}: expected {row['expected'][field]!r}, got {got[field]!r}")
        right["line_items"] += lines_match(row["expected"]["line_items"], got["line_items"])
    done = len(rows) - failed
    report = [f"# Extraction accuracy", "", f"Invoices tried: {len(rows)}; not extracted: {failed}", "",
              "| Field | Correct | Accuracy |", "|---|---|---|"]
    for field, count in sorted(right.items(), key=lambda kv: kv[1]):
        report.append(f"| {field} | {count}/{done} | {100 * count / done if done else 0:.1f}% |")
    report += ["", "## First 25 mistakes", *[f"- {m}" for m in misses[:25]]]
    generate.OUT.joinpath("accuracy_report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report[:4 + len(right) + 2]))


if __name__ == "__main__":
    main()
