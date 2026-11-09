"""
The rules: read an NOA's type, tax year and pages from the words on each page.

These rules don't care where the words came from. The text-layer backend gets them from the PDF
itself; the OCR backend gets them from Tesseract. Both hand over the same thing, a list of
PageText objects (each word with its position), and both get the same answers back.

What the rules look for was learned from CRA's public sample NOA and a reassessment found online
(docs/decisions.md, findings 14-21):

  - Type: the title line "Notice of assessment" / "Notice of reassessment", the page-2 heading
    "Tax assessment" / "Tax reassessment", and the sentence "We assessed your 2024 income tax and
    benefit return". A page counts as NOA evidence only with one of those *specific* signals plus
    one *supporting* signal (a "Tax year" row, line 23600, the phrase "income tax and benefit
    return", the T451 form code). Requiring two keeps out look-alikes: a GST/HST notice can be
    titled "Notice of assessment" but has no tax-year row; a T1 return has line 23600 but never
    says "assessed".
  - Tax year: the 4-digit value on the same row as the label "Tax year", to its right. In the
    PDF's text the label and value come out far apart, but their positions line up exactly.
  - Pages: the "Page N" marker at the top of each page, and line 23600 (net income).
"""

import re
from collections import Counter
from dataclasses import dataclass, field

from lintel.verification.contract import DocumentClass

# ---------------------------------------------------------------------------
# The input: words with positions
# ---------------------------------------------------------------------------


@dataclass
class Word:
    """One word and its box on the page. y grows downwards (0 = top of the page)."""

    text: str
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def center_x(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def center_y(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def height(self) -> float:
        return self.y1 - self.y0


@dataclass
class PageText:
    """Everything the rules need about one page."""

    position: int  # 1-based position in the upload (PDF page order, or file order for photos)
    words: list[Word]
    lines: list[str]  # the page's text lines, in reading order
    width: float
    height: float
    # How much the text lines climb or fall per unit of width (0 = perfectly level). A PDF's
    # text layer is level; a phone photo taken at a slight angle isn't, and the OCR backend
    # measures this so "same row" still works on tilted photos.
    slope: float = 0.0

    @property
    def text(self) -> str:
        return " ".join(self.lines)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

# A plausible tax year: 1990 to 2099. Street numbers like "1234" or "5678" don't qualify.
YEAR_PATTERN = re.compile(r"(19[9]\d|20\d\d)")


def normalize(text: str) -> str:
    """Lower case, single spaces, no surrounding punctuation: 'Notice of  Assessment ' -> 'notice
    of assessment'."""
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text.strip(" .,:;|")


def as_year(word_text: str) -> int | None:
    """'2024' or '2024,' -> 2024; anything else -> None."""
    match = YEAR_PATTERN.fullmatch(word_text.strip(" .,:;|()"))
    return int(match.group(1)) if match else None


def on_same_row(a: Word, b: Word, slope: float = 0.0) -> bool:
    """
    True if two words sit on the same line of the page.

    On a level page that means their vertical centres are close. On a tilted photo a line of
    text climbs (or falls) by `slope` for every unit it moves right, so we first remove the
    climb expected over the horizontal distance between the two words, then compare.
    """
    expected_climb = slope * (b.center_x - a.center_x)
    vertical_gap = (b.center_y - a.center_y) - expected_climb
    tolerance = 0.6 * max(a.height, b.height, 1.0)
    return abs(vertical_gap) <= tolerance


# ---------------------------------------------------------------------------
# Single-page readings
# ---------------------------------------------------------------------------


def find_tax_year_on_page(page: PageText) -> int | None:
    """
    The year on the "Tax year" row, or None.

    Steps:
      1. find the word "Tax" followed on the same row by the word "year" (not "Tax assessment"),
      2. look at every year-like word on that row to the right of the label,
      3. take the nearest one.
    """
    for i, first in enumerate(page.words):
        if first.text.lower() != "tax":
            continue

        # The label's second word should be the very next word, or at least nearby on the row.
        label_end = None
        for second in page.words[i + 1 : i + 4]:
            if second.text.lower().strip(":") == "year" and on_same_row(first, second, page.slope):
                label_end = second
                break
        if label_end is None:
            continue  # "Tax assessment", "Tax centre"... not the label

        candidates = []
        for word in page.words:
            year = as_year(word.text)
            if year is None:
                continue
            if word.x0 >= label_end.x1 and on_same_row(label_end, word, page.slope):
                distance = word.x0 - label_end.x1
                candidates.append((distance, year))

        if candidates:
            candidates.sort()  # nearest first
            return candidates[0][1]

    return None


def find_page_marker(page: PageText) -> int | None:
    """
    The N in "Page N" at the top of the page, or None.

    Only the top 20% of the page counts, so a sentence like "see page 2" in the body is ignored.
    """
    top_limit = page.height * 0.20
    for i, word in enumerate(page.words[:-1]):
        if word.text.lower() != "page" or word.y1 > top_limit:
            continue
        number = page.words[i + 1]
        if (
            number.text.isdigit()
            and len(number.text) <= 2
            and on_same_row(word, number, page.slope)
        ):
            return int(number.text)
    return None


BODY_SENTENCE = re.compile(
    r"we\s+(re)?assessed\s+your\s+(19[9]\d|20\d\d)\s+income\s+tax\s+and\s+benefit\s+return",
    re.IGNORECASE,
)


def find_body_sentence(page: PageText) -> tuple[int, bool] | None:
    """
    From "We assessed your 2024 income tax and benefit return": (2024, False).
    From "We reassessed your 2013 income tax and benefit return": (2013, True).
    """
    match = BODY_SENTENCE.search(page.text)
    if not match:
        return None
    return int(match.group(2)), match.group(1) is not None


def has_net_income_line(page: PageText) -> bool:
    """
    True if the page shows line 23600 (net income).

    Either the line number itself, or the row labelled "Net income" with an amount to its right.
    (OCR sometimes garbles digits, but rarely a whole label.)
    """
    for word in page.words:
        if word.text.strip(" .,") == "23600":
            return True

    for i, word in enumerate(page.words[:-1]):
        nxt = page.words[i + 1]
        if (
            word.text.lower() == "net"
            and nxt.text.lower() == "income"
            and on_same_row(word, nxt, page.slope)
        ):
            # An amount (digits, maybe with commas) further right on the same row.
            for other in page.words:
                if (
                    other.x0 > nxt.x1
                    and on_same_row(nxt, other, page.slope)
                    and re.fullmatch(r"[\d,]+(\.\d\d)?", other.text)
                ):
                    return True
    return False


def has_label(page: PageText, first: str, second: str) -> bool:
    """True if the two-word label (e.g. "Date issued") appears, its words on the same row."""
    for i, word in enumerate(page.words[:-1]):
        nxt = page.words[i + 1]
        if (
            word.text.lower() == first
            and nxt.text.lower().strip(":") == second
            and on_same_row(word, nxt, page.slope)
        ):
            return True
    return False


TITLES = {
    "notice of assessment": DocumentClass.NOA,
    "notice of reassessment": DocumentClass.REASSESSMENT,
}
HEADINGS = {
    "tax assessment": DocumentClass.NOA,
    "tax reassessment": DocumentClass.REASSESSMENT,
}


def find_line_match(page: PageText, phrases: dict[str, DocumentClass]) -> DocumentClass | None:
    """A line that IS one of the phrases (not a sentence that merely contains it)."""
    for line in page.lines:
        normalized = normalize(line)
        if normalized in phrases:
            return phrases[normalized]
    return None


# ---------------------------------------------------------------------------
# Per-page evidence
# ---------------------------------------------------------------------------


@dataclass
class PageFindings:
    position: int
    marker: int | None = None  # "Page N"
    tax_year: int | None = None  # from the "Tax year" row
    body_year: int | None = None  # from "We assessed your ..."
    specific: set[str] = field(default_factory=set)  # signals only an NOA has
    support: set[str] = field(default_factory=set)  # signals that back them up
    says_reassessment: bool = False
    has_title: bool = False
    has_date_issued: bool = False  # only page 1's Notice details box has a "Date issued" row
    has_net_income: bool = False

    @property
    def is_noa_evidence(self) -> bool:
        return bool(self.specific) and bool(self.support)


def read_page(page: PageText) -> PageFindings:
    """Collect every signal on one page."""
    findings = PageFindings(position=page.position)
    findings.marker = find_page_marker(page)
    findings.tax_year = find_tax_year_on_page(page)
    findings.has_net_income = has_net_income_line(page)
    findings.has_date_issued = has_label(page, "date", "issued")

    title = find_line_match(page, TITLES)
    if title is not None:
        findings.specific.add("title")
        findings.has_title = True
        findings.says_reassessment |= title == DocumentClass.REASSESSMENT

    heading = find_line_match(page, HEADINGS)
    if heading is not None:
        findings.specific.add("heading")
        findings.says_reassessment |= heading == DocumentClass.REASSESSMENT

    sentence = find_body_sentence(page)
    if sentence is not None:
        findings.body_year, reassessed = sentence
        findings.specific.add("body_sentence")
        findings.says_reassessment |= reassessed

    if findings.tax_year is not None:
        findings.support.add("tax_year_row")
    if findings.has_net_income:
        findings.support.add("net_income_line")
    if "income tax and benefit return" in normalize(page.text):
        findings.support.add("income_tax_return_phrase")
    if any(word.text.upper().startswith("T451") for word in page.words):
        findings.support.add("form_code")

    return findings


# ---------------------------------------------------------------------------
# What other document it looks like (for the "not an NOA" warning)
# ---------------------------------------------------------------------------

# Checked in this order: a T1 return mentions T4 slips, so T1 goes before T4.
LOOKS_LIKE_RULES = [
    ("GST/HST notice", ["gst/hst"]),
    ("Canada child benefit notice", ["canada child benefit"]),
    # "T1" itself must appear: a housing office's letter asking for the NOA also mentions the
    # "income tax and benefit return" and must not be labelled a T1 (found on the test set).
    ("T1 income tax return", ["t1 general", " t1 "]),
    ("T4 slip", ["statement of remuneration paid", " t4 "]),
]


# The batch puts it in its own optional slot (decision 78), so it goes before the other rules.
PROOF_OF_INCOME = "Proof of Income Statement"


def guess_looks_like(pages: list[PageText]) -> str | None:
    all_text = " " + normalize(" ".join(page.text for page in pages)) + " "
    # A housing office's letter may ask for a Proof of Income Statement by name, so a letter
    # isn't one (reads_as_a_letter).
    if " proof of income statement" in all_text and not reads_as_a_letter(pages):
        return PROOF_OF_INCOME
    for label, phrases in LOOKS_LIKE_RULES:
        if any(phrase in all_text for phrase in phrases):
            return label
    return None


def reads_as_a_letter(pages: list[PageText]) -> bool:
    """
    A salutation and a sign-off: a letter. A housing office's letter asking for the NOA names it
    and the tax years, which a model took for an NOA on a photo (P15, Nov 8); a notice has
    neither. Used by the batch's page labels only, not by the single-document check.
    """
    all_text = " " + normalize(" ".join(page.text for page in pages)) + " "
    return " dear " in all_text and (" sincerely" in all_text or " regards" in all_text)


# ---------------------------------------------------------------------------
# The whole document
# ---------------------------------------------------------------------------


@dataclass
class DocumentFindings:
    """The observations the rules make about a whole upload, ready for a CheckResult."""

    document_class: DocumentClass
    looks_like: str | None = None
    tax_year: int | None = None
    body_tax_year: int | None = None
    page_years: list[int | None] = field(default_factory=list)
    page_count: int = 0
    noa_pages: list[int] = field(default_factory=list)
    complete: bool | None = None


def analyze_pages(pages: list[PageText]) -> DocumentFindings:
    """Apply every rule to the pages of one upload."""
    readings = [read_page(page) for page in pages]
    page_years = [reading.tax_year for reading in readings]

    # --- Is it an NOA at all? ---
    evidence = [reading for reading in readings if reading.is_noa_evidence]
    if not evidence:
        looks_like = guess_looks_like(pages)
        return DocumentFindings(
            document_class=DocumentClass.OTHER_CRA if looks_like else DocumentClass.OTHER,
            looks_like=looks_like,
            page_years=page_years,
            page_count=len(pages),
        )

    document_class = (
        DocumentClass.REASSESSMENT
        if any(reading.says_reassessment for reading in evidence)
        else DocumentClass.NOA
    )

    # --- Which pages belong to the NOA? ---
    # Pages with any NOA signal (title, heading, body sentence, "Tax year" row, line 23600...),
    # and pages whose "Page N" continues straight on from an NOA page (like the "More information"
    # page, which prints no year).
    noa_positions: list[int] = []
    previous_marker: int | None = None
    for reading in readings:
        belongs = bool(reading.specific) or bool(reading.support)
        continues_sequence = (
            previous_marker is not None
            and reading.marker is not None
            and reading.marker == previous_marker + 1
        )
        if belongs or continues_sequence:
            noa_positions.append(reading.position)
            # OCR sometimes misses a "Page N". Then infer it: the title page is page 1, and a
            # page after page N is page N+1. That keeps the sequence going for the next page.
            if reading.marker is not None:
                previous_marker = reading.marker
            elif reading.has_title or reading.has_date_issued:
                previous_marker = 1
            elif previous_marker is not None:
                previous_marker += 1
        # Pages that don't belong break the sequence.
        else:
            previous_marker = None

    noa_readings = [reading for reading in readings if reading.position in noa_positions]

    # --- Tax year ---
    # The most common "Tax year" row value across the NOA pages (they normally all agree).
    row_years = [reading.tax_year for reading in noa_readings if reading.tax_year is not None]
    body_years = [reading.body_year for reading in noa_readings if reading.body_year is not None]
    tax_year = Counter(row_years).most_common(1)[0][0] if row_years else None
    body_tax_year = body_years[0] if body_years else None

    # No row could be read (e.g. OCR missed it): the body sentence states the same tax year.
    if tax_year is None and body_tax_year is not None:
        tax_year = body_tax_year

    # --- Completeness (decision rows 15 and 33) ---
    # 1. page 1 is present (its title, its "Date issued" row, or a "Page 1" marker),
    # 2. line 23600 appears on some NOA page,
    # 3. no page is missing in between: the highest "Page N" we read is not more than the number
    #    of NOA pages we received. Seeing "Page 3" with only two NOA pages means one is missing.
    #    This works even when OCR misses some markers, and when photos arrive out of order.
    has_first_page = any(r.has_title or r.has_date_issued or r.marker == 1 for r in noa_readings)
    has_net_income = any(r.has_net_income for r in noa_readings)
    markers = [r.marker for r in noa_readings if r.marker is not None]
    nothing_missing_between = max(markers) <= len(noa_readings) if markers else True
    complete = has_first_page and has_net_income and nothing_missing_between

    return DocumentFindings(
        document_class=document_class,
        tax_year=tax_year,
        body_tax_year=body_tax_year,
        page_years=page_years,
        page_count=len(pages),
        noa_pages=noa_positions,
        complete=complete,
    )
