import json

import pytest

from pagetriage import Signals, triage
from pagetriage.cli import main
from pagetriage.signals import text_stats
from pagetriage.triage import classify

EXPECTED = {
    "born_digital": ("born_digital", "text"),
    "table": ("born_digital", "layout"),
    "scanned": ("scanned", "ocr"),
    "mixed": ("mixed", "layout"),
    "scanned_ocr_layer": ("scanned", "text"),
    "scanned_junk_layer": ("bad_text_layer", "ocr"),
    "gibberish": ("bad_text_layer", "ocr"),
    "unmapped": ("bad_text_layer", "ocr"),
    "empty": ("empty", "skip"),
    "vector_text": ("scanned", "ocr"),
}


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_verdict(pdfs, name):
    (result,) = triage(pdfs[name])
    assert (result.verdict, result.extractor) == EXPECTED[name], result
    assert result.page == 1
    assert result.reasons


def test_unmapped_glyphs_measured(pdfs):
    (result,) = triage(pdfs["unmapped"])
    assert result.signals.garbage_ratio > 0.9


def test_invisible_text_measured(pdfs):
    (result,) = triage(pdfs["scanned_ocr_layer"])
    assert result.signals.invisible_ratio > 0.9
    assert result.signals.image_coverage > 0.9


def test_multi_page(pdfs, tmp_path):
    from pypdf import PdfWriter

    writer = PdfWriter()
    for name in ("born_digital", "scanned", "mixed"):
        writer.append(str(pdfs[name]))
    out = tmp_path / "multi.pdf"
    with open(out, "wb") as f:
        writer.write(f)
    results = triage(out)
    assert [r.page for r in results] == [1, 2, 3]
    assert [r.verdict for r in results] == ["born_digital", "scanned", "mixed"]


def test_text_stats():
    assert text_stats("   ") == (0, 0.0, -1.0)
    n, garbage, _ = text_stats("ab�")
    assert n == 4 and garbage == 0.5


def test_classify_boundaries():
    clean = dict(garbage_ratio=0.0, vowel_ratio=0.38, invisible_ratio=0.0, path_count=0)
    just_text = Signals(chars=19, image_coverage=0.0, image_count=0, **clean)
    assert classify(just_text)[0] == "empty"
    enough = Signals(chars=20, image_coverage=0.0, image_count=0, **clean)
    assert classify(enough)[0] == "born_digital"


def test_cli_table(pdfs, capsys):
    assert main([str(pdfs["scanned"])]) == 0
    out = capsys.readouterr().out
    assert "verdict" in out and "scanned" in out and "ocr" in out


def test_cli_json(pdfs, capsys):
    assert main([str(pdfs["mixed"]), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data[0]["verdict"] == "mixed"
    assert set(data[0]["signals"]) >= {"chars", "image_coverage", "garbage_ratio"}


def test_cli_bad_file(tmp_path, capsys):
    bad = tmp_path / "x.pdf"
    bad.write_bytes(b"not a pdf")
    assert main([str(bad)]) == 1
    assert "cannot read" in capsys.readouterr().err


def test_cli_missing_file(tmp_path, capsys):
    assert main([str(tmp_path / "nope.pdf")]) == 1
    assert "no such file" in capsys.readouterr().err


def test_cli_not_a_pdf(tmp_path, capsys):
    bad = tmp_path / "bad.pdf"
    bad.write_text("hello")
    assert main([str(bad)]) == 1
    assert "cannot read" in capsys.readouterr().err
