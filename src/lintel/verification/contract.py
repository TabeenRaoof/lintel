"""
The verification contract: the one result shape every checker returns.

Why this file matters
---------------------
We will compare several ways of checking an NOA: rules on the PDF's text layer, rules on OCR
text, a small vision model and a large vision model. To compare them fairly (and to swap one for
another in the app) they must all answer in exactly the same shape. That shape is CheckResult.

The split of responsibilities
-----------------------------
A checker ("backend") only reports what it OBSERVED: what kind of document it is, which tax year
is printed, which pages are there, how sharp the pages are.

It does NOT decide what is wrong. That judgment lives in one place, decide.py, which turns the
observations into issue codes. So every backend is judged by the same rules, and the rules that
decide whether an applicant sees a warning can be read in a single function.
"""

from enum import StrEnum
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Small vocabularies (enums)
#
# A StrEnum is a fixed list of allowed values that also behaves like a plain string, so
# DocumentClass.NOA == "noa" is True and it is saved to JSON as "noa".
# Using enums instead of loose strings means a typo like "reassesment" fails immediately.
# ---------------------------------------------------------------------------


class Source(StrEnum):
    """How the answer was reached."""

    TEXT_LAYER = "text_layer"  # read straight from the PDF's text: no OCR, no model
    OCR_RULES = "ocr_rules"  # page images -> OCR text -> rules
    VLM = "vlm"  # a vision-language model looked at page 1


class DocumentClass(StrEnum):
    """What kind of document this is."""

    NOA = "noa"  # Notice of Assessment
    REASSESSMENT = "reassessment"  # Notice of Reassessment: same class as an NOA for our purposes
    OTHER_CRA = "other_cra"  # another CRA document: T4 slip, T1 return, GST/HST or CCB notice...
    OTHER = "other"  # anything else: a blank page, a photo of something else...
    UNREADABLE = "unreadable"  # too blurry or dark to tell what it is


# The two classes that count as "an NOA" when we check year, pages and readability.
NOA_CLASSES = {DocumentClass.NOA, DocumentClass.REASSESSMENT}


class Issue(StrEnum):
    """
    Everything that can be wrong with an upload. Each code maps to one warning message later
    (decision 11), so a code should name ONE problem the applicant or caseworker can act on.
    """

    # --- Shown to the applicant (and the caseworker) ---
    NOT_NOA = "not_noa"  # not an NOA or reassessment; looks_like says what it seems to be
    WRONG_YEAR = "wrong_year"  # an NOA, but for a tax year this slot doesn't accept
    YEAR_NOT_FOUND = "year_not_found"  # an NOA, but we couldn't read its tax year
    MIXED_YEARS = "mixed_years"  # pages from different tax years in one upload
    MISSING_PAGES = "missing_pages"  # page 1 or the page with line 23600 is missing, or a gap
    UNREADABLE = "unreadable"  # too blurry or dark; ask for a retake

    # --- Shown to the caseworker only ---
    # The applicant can't fix these, so warning them would only confuse them.
    YEAR_MISMATCH = "year_mismatch"  # "Tax year" box and the body sentence name different years
    EXTRA_PAGES = "extra_pages"  # the file also has non-NOA pages (multi-document PDF)
    CHECK_FAILED = "check_failed"  # our checker crashed or timed out: our failure, not theirs
    # The model says NOA, but plain code found no NOA page, so nothing checked the pages
    # (decision 55, option C): it passes, and a person looks.
    MODEL_ONLY_NOA = "model_only_noa"
    # A second model doubts that a document the check passed as an NOA is one (decision 71).
    # Only ever a caseworker flag: a second opinion never warns or blocks the applicant.
    SECOND_OPINION_DOUBT = "second_opinion_doubt"


APPLICANT_ISSUES = {
    Issue.NOT_NOA,
    Issue.WRONG_YEAR,
    Issue.YEAR_NOT_FOUND,
    Issue.MIXED_YEARS,
    Issue.MISSING_PAGES,
    Issue.UNREADABLE,
}
CASEWORKER_ONLY_ISSUES = {
    Issue.YEAR_MISMATCH,
    Issue.EXTRA_PAGES,
    Issue.CHECK_FAILED,
    Issue.MODEL_ONLY_NOA,
    Issue.SECOND_OPINION_DOUBT,
}


# ---------------------------------------------------------------------------
# The result shape
#
# BaseModel comes from pydantic. It checks types when a CheckResult is created: tax_year="abc"
# raises an error instead of slipping through. That matters most for the vision model, whose JSON
# answer we can't trust to be well formed. It also turns a result into JSON with one call
# (result.model_dump_json()), which the evaluation script and the web app both need.
#
# Defaults like `= []` are safe here: pydantic gives every result its own fresh list.
# ---------------------------------------------------------------------------


class CheckResult(BaseModel):
    # --- How the answer was reached ---
    backend: str  # which checker produced this, e.g. "rules" or "qwen2.5vl:7b"
    source: Source | None = None  # None only when the check failed before getting anywhere

    # --- What the document is ---
    document_class: DocumentClass | None = None  # None = the backend gave no answer
    looks_like: str | None = None  # for OTHER_CRA / OTHER, e.g. "T4 slip"

    # --- Tax year (observations only; year_ok below is decided in decide.py) ---
    tax_year: int | None = None  # the year on the "Tax year" row (or the model's reading)
    body_tax_year: int | None = None  # the year in "We assessed your 2024 income tax and..."
    page_years: list[int | None] = []  # tax year printed on each page; None if none printed

    # --- Pages ---
    page_count: int = 0  # how many pages we received in total
    noa_pages: list[int] = []  # which of those pages (1-based) belong to the NOA
    complete: bool | None = None  # completeness rule (decision row 15); None = not checked

    # --- Readability ---
    readable: bool | None = None  # None = not checked
    page_blur_scores: list[float] = []  # sharpness per page (higher = sharper)

    # --- Vision model only ---
    # The model's own confidence number. It is NOT calibrated (a model saying 0.93 is not right
    # 93% of the time), so it is stored for analysis and never used to make a decision.
    model_self_report: float | None = None
    # A year outside 1990-2099 that the model gave for a page it says isn't a notice. Ignored,
    # since the year only matters on notices (decision 72), and kept to count as a sign of how
    # carefully a model reads.
    model_year_out_of_range: int | None = None

    # --- Filled in by verify_document() / decide_issues(), never by a backend ---
    accepted_years: list[int] = []  # the years this slot accepts (kept for traceability)
    year_ok: bool | None = None  # tax_year is one of accepted_years; None = no year to judge
    issues: list[Issue] = []
    latency_ms: int | None = None  # time from "files are on disk" to verdict
    error: str | None = None  # what went wrong if the checker crashed


def applicant_issues(result: CheckResult) -> list[Issue]:
    """The issues the applicant should be warned about. The caseworker sees all of them."""
    return [issue for issue in result.issues if issue in APPLICANT_ISSUES]


# ---------------------------------------------------------------------------
# The backend interface
#
# A Protocol describes what a checker must look like without forcing it to inherit from a base
# class: any class with a `name`, a `check()` and a `describe()` method fits. The evaluation script
# and the app only ever talk to this interface, so they don't care which checker is behind it.
# ---------------------------------------------------------------------------


class Verifier(Protocol):
    # Short name stored in CheckResult.backend, e.g. "rules" or "qwen2.5vl:7b".
    name: str

    def check(self, files: list[Path]) -> CheckResult:
        """
        Look at one uploaded document and report what you observe.

        `files` holds one PDF, or several images (phone photos arrive one image per page),
        in page order. Fill in the observation fields only; leave year_ok, issues, latency_ms
        and error alone, because verify_document() sets those.
        """
        ...

    def describe(self) -> dict:
        """
        Runtime details recorded with every evaluation row: model name, quantization, settings.
        For a model, read them from the server, not from our own config, so the record shows
        what actually ran.
        """
        ...
