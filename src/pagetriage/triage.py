"""Rule-based per-page verdicts built on measured signals."""

from __future__ import annotations

from dataclasses import dataclass
from os import PathLike
from pathlib import Path

import pypdfium2 as pdfium

from .signals import Signals, measure

# Thresholds (documented in README).
MIN_CHARS = 20  # fewer non-space characters than this = no usable text layer
SCAN_IMAGE_COVERAGE = 0.5  # images covering at least this much of the page = image page
MIXED_IMAGE_COVERAGE = 0.25  # text plus images covering at least this much = mixed
GARBAGE_RATIO = 0.10  # this share of unmapped/control/private-use chars = bad layer
VOWEL_RANGE = (0.20, 0.55)  # Latin text outside this vowel share looks like gibberish
INVISIBLE_RATIO = 0.5  # this share of invisible (render mode 3) text = OCR-style layer
VECTOR_TEXT_PATHS = 200  # no text, no images, this many paths = outlined text/drawing
TABLE_PATHS = 20  # text page with this many paths (rules, boxes) = layout-heavy

BORN_DIGITAL, SCANNED, MIXED, BAD_TEXT_LAYER, EMPTY = (
    "born_digital",
    "scanned",
    "mixed",
    "bad_text_layer",
    "empty",
)
TEXT, OCR, LAYOUT, SKIP = "text", "ocr", "layout", "skip"


@dataclass
class PageResult:
    page: int  # 1-based
    verdict: str
    extractor: str  # "text" | "ocr" | "layout" | "skip"
    reasons: list[str]
    signals: Signals


def _gibberish(s: Signals) -> bool:
    lo, hi = VOWEL_RANGE
    return s.vowel_ratio >= 0 and not lo <= s.vowel_ratio <= hi


def classify(s: Signals) -> tuple[str, str, list[str]]:
    """Return (verdict, extractor, reasons) for one page's signals."""
    image_page = s.image_coverage >= SCAN_IMAGE_COVERAGE

    if s.chars < MIN_CHARS:
        if image_page:
            return (
                SCANNED,
                OCR,
                [
                    f"image covers {s.image_coverage:.0%} of the page",
                    f"text layer has {s.chars} characters",
                ],
            )
        if s.image_count == 0 and s.path_count >= VECTOR_TEXT_PATHS:
            return (
                SCANNED,
                OCR,
                [f"no text layer but {s.path_count} vector paths (outlined text or drawing)"],
            )
        return EMPTY, SKIP, [f"text layer has {s.chars} characters and no significant images"]

    problems = []
    if s.garbage_ratio >= GARBAGE_RATIO:
        problems.append(f"{s.garbage_ratio:.0%} of characters are unmapped or control characters")
    if _gibberish(s):
        problems.append(f"vowel share {s.vowel_ratio:.0%} is implausible for Latin text")
    if problems:
        if s.invisible_ratio >= INVISIBLE_RATIO:
            problems.append(f"{s.invisible_ratio:.0%} of the text is invisible (OCR-style layer)")
        return BAD_TEXT_LAYER, OCR, problems

    if s.invisible_ratio >= INVISIBLE_RATIO and image_page:
        return (
            SCANNED,
            TEXT,
            [
                f"image covers {s.image_coverage:.0%} of the page",
                f"{s.invisible_ratio:.0%} of the text is invisible: existing OCR layer, clean",
            ],
        )

    if s.image_coverage >= MIXED_IMAGE_COVERAGE:
        return (
            MIXED,
            LAYOUT,
            [
                f"{s.chars} text characters",
                f"images cover {s.image_coverage:.0%} of the page",
            ],
        )

    reasons = [f"{s.chars} text characters, clean", f"images cover {s.image_coverage:.0%}"]
    if s.path_count >= TABLE_PATHS:
        reasons.append(f"{s.path_count} vector paths (rules or boxes), possible tables")
        return BORN_DIGITAL, LAYOUT, reasons
    return BORN_DIGITAL, TEXT, reasons


def triage(path: str | PathLike[str]) -> list[PageResult]:
    """Triage every page of the PDF at *path*."""
    pdf = pdfium.PdfDocument(Path(path))
    try:
        results = []
        for i in range(len(pdf)):
            page = pdf[i]
            try:
                signals = measure(page)
            finally:
                page.close()
            verdict, extractor, reasons = classify(signals)
            results.append(PageResult(i + 1, verdict, extractor, reasons, signals))
        return results
    finally:
        pdf.close()
