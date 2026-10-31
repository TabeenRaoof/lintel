"""
The SPECIMEN stamp, and the only way to create or save a synthetic page.

Guardrail 4: every synthetic document carries the SPECIMEN stamp, and the generator has no
unstamped mode. This module enforces it twice:
  1. new_page() is the only function the builders use to create a page, and it stamps the page
     before anything else is drawn on it.
  2. save_pdf() refuses to save if any page lacks the stamp.

The stamp is the same text, size, angle and position on every page of every class (positives and
negatives alike), so a model can't learn "stamped means NOA" as a shortcut.
"""

from pathlib import Path

import pymupdf

STAMP_TEXT = "SPECIMEN"
PAGE_WIDTH = 612  # US Letter, in points (1/72 inch), the size CRA's notices use
PAGE_HEIGHT = 792

# Where and how the stamp sits: centred, rising at 35 degrees, light grey, partly transparent
# (like the SAMPLE watermark on CRA's public sample) so the page underneath stays readable.
_STAMP_PIVOT = pymupdf.Point(PAGE_WIDTH / 2, PAGE_HEIGHT / 2)
_STAMP_START = pymupdf.Point(PAGE_WIDTH / 2 - 235, PAGE_HEIGHT / 2 + 30)
_STAMP_SIZE = 96


def new_page(document: pymupdf.Document) -> pymupdf.Page:
    """Add a blank Letter page to `document`, already stamped."""
    page = document.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    page.insert_text(
        _STAMP_START,
        STAMP_TEXT,
        fontsize=_STAMP_SIZE,
        fontname="hebo",  # Helvetica Bold
        color=(0.55, 0.55, 0.55),
        fill_opacity=0.30,
        morph=(_STAMP_PIVOT, pymupdf.Matrix(35)),  # rotate 35 degrees around the page centre
    )
    return page


def page_is_stamped(page: pymupdf.Page) -> bool:
    return len(page.search_for(STAMP_TEXT)) > 0


def save_pdf(document: pymupdf.Document, path: Path) -> None:
    """Save the document, but only if every page carries the stamp."""
    for index, page in enumerate(document):
        if not page_is_stamped(page):
            raise RuntimeError(f"Refusing to save {path.name}: page {index + 1} has no stamp.")
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path, garbage=3, deflate=True)
