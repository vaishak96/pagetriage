"""Command line interface."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict

from .triage import PageResult, triage


def format_table(results: list[PageResult]) -> str:
    rows = [("page", "verdict", "extractor", "reasons")]
    rows += [(str(r.page), r.verdict, r.extractor, "; ".join(r.reasons)) for r in results]
    widths = [max(len(row[i]) for row in rows) for i in range(3)]
    lines = [
        "  ".join(cell.ljust(w) for cell, w in zip(row[:3], widths)) + "  " + row[3] for row in rows
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pagetriage", description="Per-page PDF triage: text, OCR or layout extraction?"
    )
    parser.add_argument("pdf", help="path to a PDF file")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args(argv)

    if not os.path.isfile(args.pdf):
        print(f"pagetriage: no such file: {args.pdf}", file=sys.stderr)
        return 1
    try:
        results = triage(args.pdf)
    except Exception as exc:  # pdfium raises generic errors for unreadable files
        print(f"pagetriage: cannot read {args.pdf}: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps([asdict(r) for r in results], indent=2))
    else:
        print(format_table(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
