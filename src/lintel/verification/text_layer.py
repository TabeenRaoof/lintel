"""
The text-layer backend: read an NOA straight from a PDF's built-in text. No OCR, no model.

NOAs downloaded from CRA My Account are text PDFs (decision row 4), so for them this is
near-instant and as accurate as the rules. Scans and photos have no text layer; for those this
backend raises NoTextLayerError and the rules pipeline falls back to OCR.
"""

from pathlib import Path

import pymupdf

from lintel.verification.contract import CheckResult, Source
from lintel.verification.rules import PageText, Word, analyze_pages

# Fewer words than this across the whole upload means there's no usable text layer.
MIN_WORDS_FOR_TEXT_LAYER = 10

# A cap on pages read, so a huge upload can't tie up the server. An NOA has 2-4 pages.
MAX_PAGES = 30


class NoTextLayerError(Exception):
    """The upload has no usable text layer (a scan, a photo, or not a PDF)."""


def read_pdf_pages(pdf_path: Path, first_position: int = 1) -> list[PageText]:
    """Read every page's words (with positions) and lines from a PDF."""
    pages: list[PageText] = []

    with pymupdf.open(pdf_path) as document:
        if document.needs_pass:
            raise ValueError("The PDF is password-protected.")
        if document.page_count > MAX_PAGES:
            raise ValueError(f"The PDF has {document.page_count} pages; the limit is {MAX_PAGES}.")

        for index, page in enumerate(document):
            # Each entry: (x0, y0, x1, y1, word, block_no, line_no, word_no)
            words = [
                Word(text=entry[4], x0=entry[0], y0=entry[1], x1=entry[2], y1=entry[3])
                for entry in page.get_text("words")
            ]
            lines = [line.strip() for line in page.get_text("text").splitlines() if line.strip()]
            pages.append(
                PageText(
                    position=first_position + index,
                    words=words,
                    lines=lines,
                    width=page.rect.width,
                    height=page.rect.height,
                )
            )

    return pages


class TextLayerVerifier:
    name = "text_layer"

    def check(self, files: list[Path]) -> CheckResult:
        pages: list[PageText] = []
        for file_path in files:
            if file_path.suffix.lower() != ".pdf":
                raise NoTextLayerError(f"{file_path.name} is not a PDF")
            pages += read_pdf_pages(file_path, first_position=len(pages) + 1)

        word_count = sum(len(page.words) for page in pages)
        if word_count < MIN_WORDS_FOR_TEXT_LAYER:
            raise NoTextLayerError(f"only {word_count} words in the text layer")

        findings = analyze_pages(pages)

        return CheckResult(
            backend=self.name,
            source=Source.TEXT_LAYER,
            document_class=findings.document_class,
            looks_like=findings.looks_like,
            tax_year=findings.tax_year,
            body_tax_year=findings.body_tax_year,
            page_years=findings.page_years,
            page_count=findings.page_count,
            noa_pages=findings.noa_pages,
            complete=findings.complete,
            # A text layer means a digital document: there's nothing blurry to read.
            readable=True,
        )

    def describe(self) -> dict:
        return {"backend": self.name, "pymupdf": pymupdf.VersionBind}
