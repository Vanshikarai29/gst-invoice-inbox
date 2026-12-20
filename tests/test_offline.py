import random

from app.offline import parse_sample_layout
from tools import generate


def text_of(invoice):
    import io
    import pdfplumber
    with pdfplumber.open(io.BytesIO(generate.render(invoice))) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


def test_offline_reader_matches_the_sample_layout_including_planted_errors():
    rng = random.Random(5)
    for index in range(40):
        invoice = generate.make_invoice(index, rng)
        error = generate.ERRORS.get(index % 15)
        if error and error != "duplicate":
            generate.plant(invoice, error)
        assert parse_sample_layout(text_of(invoice)) == invoice


def test_other_layouts_are_refused():
    assert parse_sample_layout("INVOICE 17\nTotal due: 500") is None
    assert parse_sample_layout("") is None
