"""Measure per-page signals with pypdfium2. No verdict logic here."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass

import pypdfium2 as pdfium
import pypdfium2.raw as raw

INVISIBLE_RENDER_MODE = 3


@dataclass
class Signals:
    """Measured facts about one page (all ratios are in 0..1)."""

    chars: int  # non-whitespace characters in the text layer
    garbage_ratio: float  # U+FFFD, control, private-use or unassigned chars / chars
    vowel_ratio: float  # vowels / Latin letters (-1.0 when too few Latin letters to judge)
    invisible_ratio: float  # chars drawn with text render mode 3 / chars
    image_coverage: float  # image area / page area (overlaps counted twice, capped at 1)
    image_count: int
    path_count: int  # vector path objects (rules, boxes, outlined glyphs)


def _is_garbage(ch: str) -> bool:
    o = ord(ch)
    if ch == "�" or 0xE000 <= o <= 0xF8FF or o >= 0xF0000:
        return True
    return o < 32 or 0x7F <= o < 0xA0 or o == 0xFFFE or o == 0xFFFF


def text_stats(text: str) -> tuple[int, float, float]:
    """Return (non-space char count, garbage ratio, vowel ratio) for a text string."""
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return 0, 0.0, -1.0
    garbage = sum(_is_garbage(c) for c in chars) / len(chars)
    letters = [c.lower() for c in chars if c.isalpha() and c.isascii()]
    vowel = sum(c in "aeiou" for c in letters) / len(letters) if len(letters) >= 40 else -1.0
    return len(chars), garbage, vowel


def _invisible_chars(textpage: pdfium.PdfTextPage, obj: pdfium.PdfObject) -> int:
    """Non-space chars in a text object drawn with render mode 3, else 0."""
    if raw.FPDFTextObj_GetTextRenderMode(obj.raw) != INVISIBLE_RENDER_MODE:
        return 0
    nbytes = raw.FPDFTextObj_GetText(obj.raw, textpage.raw, None, 0)
    buf = (ctypes.c_ushort * (nbytes // 2 + 1))()
    raw.FPDFTextObj_GetText(obj.raw, textpage.raw, buf, nbytes)
    text = ctypes.string_at(buf, max(nbytes - 2, 0)).decode("utf-16-le", "replace")
    return sum(not c.isspace() for c in text)


def measure(page: pdfium.PdfPage) -> Signals:
    textpage = page.get_textpage()
    chars, garbage, vowel = text_stats(textpage.get_text_range())

    width, height = page.get_size()
    page_area = max(width * height, 1.0)
    image_area = 0.0
    image_count = path_count = invisible = 0
    for obj in page.get_objects():
        if obj.type == raw.FPDF_PAGEOBJ_IMAGE:
            left, bottom, right, top = obj.get_bounds()
            w = max(min(right, width) - max(left, 0.0), 0.0)
            h = max(min(top, height) - max(bottom, 0.0), 0.0)
            image_area += w * h
            image_count += 1
        elif obj.type == raw.FPDF_PAGEOBJ_PATH:
            path_count += 1
        elif obj.type == raw.FPDF_PAGEOBJ_TEXT:
            invisible += _invisible_chars(textpage, obj)
    textpage.close()

    return Signals(
        chars=chars,
        garbage_ratio=round(garbage, 4),
        vowel_ratio=round(vowel, 4),
        invisible_ratio=round(min(invisible / chars, 1.0), 4) if chars else 0.0,
        image_coverage=round(min(image_area / page_area, 1.0), 4),
        image_count=image_count,
        path_count=path_count,
    )
