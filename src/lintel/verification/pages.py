"""
Reading one page at a time, for the batch upload (decision 62).

The single-document check (verify_document) answers "is this upload a complete NOA for the right
year?". A batch upload first has to know what each page is, so the pages can be sorted into
documents (grouping.py). Every page classifier answers in the same shape, the dataset v2 labels
(docs/dataset-v2-spec.md), so a fine-tuned model can replace the base one without changing
anything else:

  - doc_type: what the page is part of (noa, reassessment, other_cra, housing_letter, pay_stub,
    other)
  - page_role: first_page (page 1 of an NOA or reassessment), other_page, or not_noa
  - shows_line_23600: the page shows line 23600 (net income)
  - tax_year: the year PRINTED on this page, in the "Tax year" box, else None. A document's year
    is worked out later from its pages, in plain code.
  - readable: false if the page is too blurry or dark to read

Three classifiers (BATCH_BACKEND):
  - RulesPageClassifier ("rules"): the rules of the single-document check, applied to each page
    alone. It also reads the "Page N" marker, which helps grouping.
  - VisionPageClassifier ("vlm:<model>"): a self-hosted model through Ollama, one request per
    page. It also reads "Page N" (page_number, besides the dataset v2 labels).
  - CombinedPageClassifier ("rules+vlm:<model>"): both on every page, merged in plain code, each
    trusted for what it reads well (its docstring). The one the demo uses (decision 76).
"""

import base64
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import httpx
import pymupdf
from PIL import Image, ImageOps
from pydantic import BaseModel, Field, model_validator

from lintel.verification import ocr, rules
from lintel.verification.text_layer import MAX_PAGES, MIN_WORDS_FOR_TEXT_LAYER, read_pdf_pages
from lintel.verification.vlm import (
    CHAT_SETTINGS,
    DEFAULT_OLLAMA_URL,
    IMAGE_MAX_SIDE,
    YEAR_MAX,
    YEAR_MIN,
    drop_year_off_notices,
    encode_jpeg,
    ollama_client,
)


class PageType(StrEnum):
    NOA = "noa"
    REASSESSMENT = "reassessment"
    OTHER_CRA = "other_cra"  # T4 slip, T1 return, GST/HST or CCB notice...
    HOUSING_LETTER = "housing_letter"
    PAY_STUB = "pay_stub"
    OTHER = "other"


NOA_PAGE_TYPES = {PageType.NOA, PageType.REASSESSMENT}


class PageRole(StrEnum):
    FIRST_PAGE = "first_page"  # page 1 of an NOA or reassessment
    OTHER_PAGE = "other_page"  # any other page of an NOA or reassessment
    NOT_NOA = "not_noa"


class PageLabels(BaseModel):
    """The dataset v2 answer for one page: what a model is trained to say."""

    doc_type: PageType
    page_role: PageRole
    shows_line_23600: bool
    tax_year: int | None = Field(default=None, ge=YEAR_MIN, le=YEAR_MAX)
    readable: bool

    @model_validator(mode="before")
    @classmethod
    def ignore_year_off_notices(cls, data):
        """The same year rule as the single-document check (decision 72)."""
        return drop_year_off_notices(data, "doc_type")[0]


class PageReading(PageLabels):
    """One page of a batch: its labels, where it came from, and two extras for the table."""

    file_index: int  # which uploaded file (0-based)
    page_in_file: int  # 1-based
    marker: int | None = None  # the N in "Page N"
    looks_like: str | None = None  # e.g. "T4 slip", for the applicant's table
    # The year the rules read in the page's text (OCR or a PDF's text layer), if any. When a
    # document's pages disagree, it counts twice (grouping.GroupedDocument.tax_year).
    rules_year: int | None = None


@dataclass
class BatchFile:
    path: Path
    is_pdf: bool


class TooManyPages(ValueError):
    pass


# What the rules say a page with no text at all looks like. Not a finding about what it is: OCR
# also reads nothing on some dark or tilted photos of real pages.
BLANK_PAGE = "blank page or non-document"
LETTER = "letter"


def role_from_page_number(
    doc_type: PageType, page_number: int | None, fallback: PageRole
) -> PageRole:
    """Page 1 of a notice is the page that says "Page 1". Without a number, `fallback`."""
    if doc_type not in NOA_PAGE_TYPES:
        return PageRole.NOT_NOA
    if page_number is None:
        return fallback
    return PageRole.FIRST_PAGE if page_number == 1 else PageRole.OTHER_PAGE


# ---------------------------------------------------------------------------
# The rules, one page at a time
# ---------------------------------------------------------------------------


def labels_from_rules(
    page: rules.PageText, readable: bool, has_text: bool
) -> tuple[PageLabels, int | None, str | None]:
    """
    The rules' reading of a single page.

    A page counts as an NOA page when it carries NOA evidence (a specific signal such as the title
    plus a supporting one, as in the single-document check), or when it shows the "Tax year" box
    or line 23600 and looks like no other document. That second case is page 3 of an NOA, which
    has the "Tax year" box but no title. A T1 return also has line 23600, but it names itself
    ("T1 General") and so is caught as another CRA document first.
    """
    findings = rules.read_page(page)
    looks_like = rules.guess_looks_like([page])
    structural = findings.tax_year is not None or findings.has_net_income

    if findings.is_noa_evidence or (structural and looks_like is None):
        doc_type = PageType.REASSESSMENT if findings.says_reassessment else PageType.NOA
        is_first = (
            findings.has_title
            or findings.has_date_issued
            or findings.marker == 1
            or findings.body_year is not None
        )
        role = PageRole.FIRST_PAGE if is_first else PageRole.OTHER_PAGE
        looks_like = None
    else:
        doc_type = PageType.OTHER_CRA if looks_like else PageType.OTHER
        role = PageRole.NOT_NOA
        if looks_like is None and rules.reads_as_a_letter([page]):
            looks_like = LETTER
        if not has_text and readable:
            looks_like = BLANK_PAGE

    labels = PageLabels(
        doc_type=doc_type,
        page_role=role,
        shows_line_23600=findings.has_net_income,
        tax_year=findings.tax_year,
        readable=readable,
    )
    return labels, findings.marker, looks_like


class RulesPageClassifier:
    """Text layer for PDFs that have one, OCR for everything else; then the rules, page by page."""

    name = "rules"

    def __init__(self, max_parallel_pages: int = 4):
        self.max_parallel_pages = max_parallel_pages

    def _read_file(self, file: BatchFile) -> list[tuple[rules.PageText, bool, bool]]:
        """(words, readable, has_text) for each page of one file."""
        if file.is_pdf:
            pages = read_pdf_pages(file.path)
            if sum(len(page.words) for page in pages) >= MIN_WORDS_FOR_TEXT_LAYER:
                return [(page, True, bool(page.words)) for page in pages]
        images = ocr.load_page_images([file.path])
        with ThreadPoolExecutor(max_workers=self.max_parallel_pages) as pool:
            readings = list(pool.map(ocr.read_page, images))
        return [(r.text, r.readable, r.has_text) for r in readings]

    def classify(self, files: list[BatchFile]) -> list[PageReading]:
        result: list[PageReading] = []
        for file_index, file in enumerate(files):
            for page_in_file, (text, readable, has_text) in enumerate(
                self._read_file(file), start=1
            ):
                labels, marker, looks_like = labels_from_rules(text, readable, has_text)
                result.append(
                    PageReading(
                        **labels.model_dump(),
                        file_index=file_index,
                        page_in_file=page_in_file,
                        marker=marker,
                        looks_like=looks_like,
                        rules_year=labels.tax_year,
                    )
                )
                if len(result) > MAX_PAGES:
                    raise TooManyPages(f"More than {MAX_PAGES} pages uploaded.")
        return result

    def describe(self) -> dict:
        return {"page_classifier": self.name}


# ---------------------------------------------------------------------------
# A vision model, one page at a time
# ---------------------------------------------------------------------------

PAGE_PROMPT = """You sort pages uploaded to a Canadian housing application portal.
Look at this one page and answer in JSON with these fields:
- doc_type: "noa" for a page of a Notice of Assessment for income tax, "reassessment" for a page
  of a Notice of Reassessment, "other_cra" for any other tax-agency document (a T4 slip, a T1
  return, a GST/HST or Canada child benefit notice), "housing_letter" for a letter from a housing
  office, "pay_stub" for a pay stub, "other" for anything else.
- page_role: "first_page" if this is page 1 of a Notice of Assessment or Reassessment,
  "other_page" for its other pages, "not_noa" for every other kind of page.
- page_number: the number printed after the word "Page" at the top right corner of the page
  (for "Page 2", 2), or null if the page shows no page number.
- shows_line_23600: true if the page shows line 23600 (net income), else false.
- tax_year: the year printed next to the label "Tax year" on this page, as a number, or null.
  Not the "Date issued" year, and not any other year on the page.
- readable: false if the page is too blurry or dark to read, else true."""

PAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "doc_type": {"type": "string", "enum": [t.value for t in PageType]},
        "page_role": {"type": "string", "enum": [r.value for r in PageRole]},
        "page_number": {"type": ["integer", "null"]},
        "shows_line_23600": {"type": "boolean"},
        "tax_year": {"type": ["integer", "null"]},
        "readable": {"type": "boolean"},
    },
    "required": [
        "doc_type",
        "page_role",
        "page_number",
        "shows_line_23600",
        "tax_year",
        "readable",
    ],
}


class ModelPageLabels(PageLabels):
    """
    The model's answer: the dataset v2 labels plus the printed page number. gemma3:4b called
    17 of the 20 later pages of batch 1's photographed NOAs "first_page", so grouping split the
    notices into one-page documents; it read the "Page N" number right on all 36 pages (Nov 8).
    So a page's role comes from its number when it has one (role_from_page_number).
    """

    page_number: int | None = None

    @model_validator(mode="after")
    def ignore_odd_page_numbers(self):
        if self.page_number is not None and not 1 <= self.page_number <= MAX_PAGES:
            self.page_number = None
        return self


# What the applicant's table says for every page the model calls something other than an NOA.
# Its doc_type is the nearest of six answers, so on Nov 7 gemma3:4b called an invoice "other_cra"
# and a business letter "housing_letter"; the table only says what the batch acts on (Tabeen).
MODEL_NOT_NOA = "not a Notice of Assessment"


def page_images(file: BatchFile) -> list[Image.Image]:
    """Every page of a file as an upright RGB image (PDF pages rendered at 150 dpi)."""
    if file.is_pdf:
        images = []
        with pymupdf.open(file.path) as document:
            for page in document:
                pixmap = page.get_pixmap(dpi=150)
                images.append(Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples))
        return images
    with Image.open(file.path) as opened:
        return [ImageOps.exif_transpose(opened).convert("RGB")]


class VisionPageClassifier:
    """
    One Ollama request per page, answering the dataset v2 labels. The base model now; the
    fine-tuned model later, with the same prompt and schema.

    The model's labels are used as they are: grouping and the slot proposal are plain code, and
    after the applicant confirms, every document still goes through the usual single-document
    check before anything is accepted.
    """

    def __init__(
        self,
        model: str,
        ollama_url: str | None = None,
        client: httpx.Client | None = None,
        image_max_side: int = IMAGE_MAX_SIDE,
        api_key: str | None = None,
    ):
        self.model = model
        self.name = f"vlm:{model}"
        self.base_url = (ollama_url or DEFAULT_OLLAMA_URL).rstrip("/")
        self.client = client or ollama_client(api_key)
        self.image_max_side = image_max_side

    def ask_model(self, jpeg: bytes) -> ModelPageLabels:
        response = self.client.post(
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "messages": [
                    {
                        "role": "user",
                        "content": PAGE_PROMPT,
                        "images": [base64.b64encode(jpeg).decode("ascii")],
                    }
                ],
                **CHAT_SETTINGS,  # thinking off (decision 50), the 4,096-token context...
                "format": PAGE_SCHEMA,  # ...with this classifier's own answer shape
            },
        )
        response.raise_for_status()
        return ModelPageLabels(**json.loads(response.json()["message"]["content"]))

    def classify(self, files: list[BatchFile]) -> list[PageReading]:
        result: list[PageReading] = []
        for file_index, file in enumerate(files):
            for page_in_file, image in enumerate(page_images(file), start=1):
                if len(result) >= MAX_PAGES:
                    raise TooManyPages(f"More than {MAX_PAGES} pages uploaded.")
                labels = self.ask_model(encode_jpeg(image, self.image_max_side))
                role = role_from_page_number(labels.doc_type, labels.page_number, labels.page_role)
                result.append(
                    PageReading(
                        **labels.model_dump(exclude={"page_number", "page_role"}),
                        page_role=role,
                        file_index=file_index,
                        page_in_file=page_in_file,
                        marker=labels.page_number,
                        looks_like=None if labels.doc_type in NOA_PAGE_TYPES else MODEL_NOT_NOA,
                    )
                )
        return result

    def describe(self) -> dict:
        return {"page_classifier": self.name, "image_max_side": self.image_max_side}


# ---------------------------------------------------------------------------
# Both, merged
# ---------------------------------------------------------------------------


def merge_page(by_rules: PageReading, by_model: PageReading) -> PageReading:
    """
    One page's labels from the rules' reading and the model's (CombinedPageClassifier).

      1. What it is: a document the rules recognised by name (a T4, a GST/HST notice, a letter);
         else an NOA page if either reader saw one (a reassessment if either says so); else the
         model's answer.
      2. "Page N" and the tax year: the rules' reading, else the model's (but not on a page the
         rules recognised: the model's year there came with its wrong idea of the page). The
         page's role follows from its number.
      3. Readable if either could read it.
    """
    recognised = by_rules.doc_type not in NOA_PAGE_TYPES and by_rules.looks_like not in (
        None,
        BLANK_PAGE,
    )
    if recognised:
        doc_type, looks_like = by_rules.doc_type, by_rules.looks_like
    elif by_rules.doc_type in NOA_PAGE_TYPES or by_model.doc_type in NOA_PAGE_TYPES:
        either_says = {by_rules.doc_type, by_model.doc_type}
        doc_type = PageType.REASSESSMENT if PageType.REASSESSMENT in either_says else PageType.NOA
        looks_like = None
    else:
        doc_type, looks_like = by_model.doc_type, by_model.looks_like

    marker = by_rules.marker if by_rules.marker is not None else by_model.marker
    tax_year = by_rules.tax_year
    if tax_year is None and not recognised:
        tax_year = by_model.tax_year
    role_without_number = (
        by_rules.page_role if by_rules.doc_type in NOA_PAGE_TYPES else by_model.page_role
    )
    return PageReading(
        doc_type=doc_type,
        page_role=role_from_page_number(doc_type, marker, role_without_number),
        shows_line_23600=by_rules.shows_line_23600 or by_model.shows_line_23600,
        tax_year=tax_year,
        readable=by_rules.readable or by_model.readable,
        file_index=by_rules.file_index,
        page_in_file=by_rules.page_in_file,
        marker=marker,
        looks_like=looks_like,
        rules_year=by_rules.tax_year,
    )


class CombinedPageClassifier:
    """
    The rules and a model on every page, at the same time, merged in plain code (merge_page).

    On batch 1's phone photos (Nov 8, results.md) the two fail in different ways:
      - the rules read printed text exactly when OCR manages to read it: "Page N", the year in
        the "Tax year" box, names such as "GST/HST" or "Statement of Remuneration Paid". They
        were never wrong about these on the 36 pages, but missed them on many;
      - gemma3:4b saw every page, but took the housing office's letter and the GST/HST "Notice of
        assessment" for NOAs, and now and then read a year from the wrong place (on P01's page
        1, probably the street number).
    The two run side by side, so the batch takes about as long as the slower of them.
    """

    def __init__(self, rules_classifier: RulesPageClassifier, model: VisionPageClassifier):
        self.rules = rules_classifier
        self.model = model
        self.name = f"rules+{model.name}"

    def classify(self, files: list[BatchFile]) -> list[PageReading]:
        with ThreadPoolExecutor(max_workers=2) as pool:
            by_rules = pool.submit(self.rules.classify, files)
            by_model = pool.submit(self.model.classify, files)
            pairs = list(zip(by_rules.result(), by_model.result(), strict=True))
        return [merge_page(rules_page, model_page) for rules_page, model_page in pairs]

    def describe(self) -> dict:
        return {**self.model.describe(), "page_classifier": self.name}


def make_page_classifier(name: str, ollama_url: str | None = None, api_key: str | None = None):
    """'rules', 'vlm:<ollama model>' or 'rules+vlm:<ollama model>' (BATCH_BACKEND)."""
    if name == "rules":
        return RulesPageClassifier()
    if name.startswith("vlm:"):
        return VisionPageClassifier(
            model=name.removeprefix("vlm:"), ollama_url=ollama_url, api_key=api_key
        )
    if name.startswith("rules+vlm:"):
        model = make_page_classifier(name.removeprefix("rules+"), ollama_url, api_key)
        return CombinedPageClassifier(RulesPageClassifier(), model)
    raise ValueError(
        f"Unknown page classifier {name!r}: use 'rules', 'vlm:<model>' or 'rules+vlm:<model>'."
    )
