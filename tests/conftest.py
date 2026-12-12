"""Synthetic PDF fixtures, generated at test time (no binary files in the repo)."""

from __future__ import annotations

import io
import random

import pytest
from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

PAGE_W, PAGE_H = 595, 842  # A4 in points

PROSE = (
    "The committee reviewed the annual report and agreed that the budget for the coming "
    "year should reflect the priorities set out in the earlier discussion. Members noted "
    "that several departments had already submitted their estimates, and that the remaining "
    "figures would arrive before the end of the month. "
)


def _scan_image(width: int = 1240, height: int = 1754) -> ImageReader:
    """A page-sized raster that looks like a scan: noisy white with dark text-like lines."""
    img = Image.new("L", (width, height), 245)
    draw = ImageDraw.Draw(img)
    rng = random.Random(0)
    for y in range(120, height - 120, 40):
        draw.text((100, y), PROSE[: rng.randint(60, 120)], fill=20)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def _write_prose(c: Canvas, lines: int = 30) -> None:
    c.setFont("Helvetica", 10)
    words = PROSE.split()
    y = PAGE_H - 60
    for i in range(lines):
        c.drawString(50, y, " ".join(words[(i * 9) % 30 : (i * 9) % 30 + 14]))
        y -= 14


def _canvas(path) -> Canvas:
    return Canvas(str(path), pagesize=(PAGE_W, PAGE_H))


def _invisible_text(c: Canvas, text: str) -> None:
    t = c.beginText(50, PAGE_H - 100)
    t.setFont("Helvetica", 10)
    t.setTextRenderMode(3)
    for i in range(0, len(text), 80):
        t.textLine(text[i : i + 80])
    c.drawText(t)


def _raw_pdf_unmapped(path) -> None:
    """Hand-built PDF whose font maps every code to private-use / replacement characters."""
    cmap = (
        "/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
        "/CMapName /Adobe-Identity-UCS def /CMapType 2 def\n"
        "1 begincodespacerange <00> <FF> endcodespacerange\n"
        "1 beginbfrange <20> <7E> <E020> endbfrange\n"
        "endcmap CMapName currentdict /CMap defineresource pop end end"
    )
    text = " ".join(["Total amount payable within thirty days"] * 4)
    content = f"BT /F1 12 Tf 50 780 Td ({text}) Tj ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        "/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 6 0 R >>",
        f"<< /Length {len(cmap)} >>\nstream\n{cmap}\nendstream",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    path.write_bytes(out)


@pytest.fixture(scope="session")
def pdfs(tmp_path_factory):
    """Dict of name -> path of one-page synthetic PDFs, one per verdict path."""
    d = tmp_path_factory.mktemp("pdfs")
    paths = {}

    def make(name, draw):
        path = d / f"{name}.pdf"
        c = _canvas(path)
        draw(c)
        c.save()
        paths[name] = path

    def born_digital(c):
        _write_prose(c)

    def table(c):
        _write_prose(c, lines=10)
        for i in range(15):
            c.line(50, 600 - i * 20, 545, 600 - i * 20)
        for i in range(6):
            c.line(50 + i * 99, 600, 50 + i * 99, 320)

    def scanned(c):
        c.drawImage(_scan_image(), 0, 0, PAGE_W, PAGE_H)

    def mixed(c):
        _write_prose(c, lines=20)
        c.drawImage(_scan_image(600, 400), 50, 100, 495, 330)

    def scanned_ocr_layer(c):
        c.drawImage(_scan_image(), 0, 0, PAGE_W, PAGE_H)
        _invisible_text(c, PROSE * 2)

    def scanned_junk_layer(c):
        c.drawImage(_scan_image(), 0, 0, PAGE_W, PAGE_H)
        _invisible_text(c, "xkqzv wrtpl zxcvb nmhgf qwrtp sdfgh jklzx cvbnm " * 6)

    def gibberish(c):
        c.setFont("Helvetica", 10)
        for i in range(30):
            c.drawString(
                50, PAGE_H - 60 - i * 14, "xkqzv wrtpl zxcvb nmhgf qwrtp sdfgh jklzx cvbnm"
            )

    def empty(c):
        c.drawString(10, 10, " ")  # reportlab drops pages with no content

    def vector_text(c):
        for i in range(250):
            c.line(
                50 + (i % 25) * 20, 700 - (i // 25) * 20, 60 + (i % 25) * 20, 710 - (i // 25) * 20
            )

    for name, fn in {
        "born_digital": born_digital,
        "table": table,
        "scanned": scanned,
        "mixed": mixed,
        "scanned_ocr_layer": scanned_ocr_layer,
        "scanned_junk_layer": scanned_junk_layer,
        "gibberish": gibberish,
        "empty": empty,
        "vector_text": vector_text,
    }.items():
        make(name, fn)

    _raw_pdf_unmapped(d / "unmapped.pdf")
    paths["unmapped"] = d / "unmapped.pdf"
    return paths
