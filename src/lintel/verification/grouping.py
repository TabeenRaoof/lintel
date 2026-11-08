"""
Sorting a batch's pages into documents, in plain code (decision 62; no model decides this).

Pages arrive in upload order: every page of each file, file by file. Each page has already been
labelled on its own (pages.py). This walks through them once and decides, for each page, whether
it continues the document before it or starts a new one.

A page CONTINUES the previous document only if all of these hold:

  1. Same file, or both files are single photos. A PDF never joins another file, so "NOA 2024.pdf"
     and "NOA 2025.pdf" stay apart even if their years can't be read. Photos (one page per file)
     can join, because a 3-page NOA is usually 3 photos.
  2. Both are readable. An unreadable page is always a document of its own, so the applicant sees
     it and can retake it, instead of it hiding inside another document. The pages either side
     of it are still compared with each other, so one blurry photo in the middle of an NOA's
     photos doesn't split the NOA in two.
  3. For NOA pages (NOA or reassessment): the previous document is an NOA too, and either
       - its "Page N" carries straight on from the document's last page (2 after 1, 3 after 2)
         and repeats none of the document's numbers. Then the years aren't compared: a misread
         year shouldn't split a notice whose page numbers run on (on batch 1's photos a model
         read 2004 on P01's page 1, probably the street number). Or
       - the printed years agree (a page with no year printed agrees with any year), the page
         isn't a second page 1 (two page 1s means two notices), and its "Page N" doesn't repeat
         a number the document already has.
     NOA and reassessment pages can join each other: a reassessment's page 3 shows only the "Tax
     year" box, so on its own it reads as an NOA page. A reassessment's page 1 after an NOA's
     page 1 is still split off by the second-page-1 rule.
  4. A page with no NOA signs joins an NOA document only when its "Page N" carries straight on
     from the document's last page: the "More information" page, which prints no year. The rules
     call it "other"; a model often says "another tax-agency document", which joins too unless
     the rules recognised the page as a document of its own (a T4, a letter).
  5. A page that isn't an NOA page joins the one before only when it is the same kind and its
     "Page N" carries straight on from it (a letter's "Page 2 of 2" after its page 1). Being the
     same kind isn't enough: a T4 and a GST/HST notice uploaded one after the other are both
     "other CRA documents", and joining them made one wrong document (decision 68).

A document's type and year come from its pages: a reassessment if any page says so, and the
year printed on most of its pages, where a year the rules read in the text counts twice (on
photos the rules are seldom wrong about a year when they read one at all). A tie means no year:
the applicant is asked to choose.

Photo order isn't fixed: page 2 may be photographed before page 1. That's why rule 3 splits on a
second page 1, not on any page 1.
"""

from collections import Counter
from dataclasses import dataclass, field

from lintel.verification.pages import (
    MODEL_NOT_NOA,
    NOA_PAGE_TYPES,
    BatchFile,
    PageReading,
    PageRole,
    PageType,
)


@dataclass
class GroupedDocument:
    pages: list[PageReading] = field(default_factory=list)

    @property
    def is_noa(self) -> bool:
        return any(page.doc_type in NOA_PAGE_TYPES for page in self.pages)

    @property
    def doc_type(self) -> PageType:
        if self.is_noa:
            if any(page.doc_type == PageType.REASSESSMENT for page in self.pages):
                return PageType.REASSESSMENT
            return PageType.NOA
        return Counter(page.doc_type for page in self.pages).most_common(1)[0][0]

    @property
    def years(self) -> set[int]:
        """Every year printed on its pages."""
        return {page.tax_year for page in self.pages if page.tax_year is not None}

    @property
    def tax_year(self) -> int | None:
        """The year on most pages, a year the rules read counting twice; a tie: None."""
        votes: Counter[int] = Counter()
        for page in self.pages:
            if page.tax_year is not None:
                votes[page.tax_year] += 2 if page.rules_year == page.tax_year else 1
        ranked = votes.most_common()
        if not ranked or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]):
            return None
        return ranked[0][0]

    @property
    def readable(self) -> bool:
        return all(page.readable for page in self.pages)

    @property
    def looks_like(self) -> str | None:
        if self.is_noa:
            return None
        return next((page.looks_like for page in self.pages if page.looks_like), None)

    @property
    def has_first_page(self) -> bool:
        return any(page.page_role == PageRole.FIRST_PAGE for page in self.pages)

    @property
    def markers(self) -> set[int]:
        return {page.marker for page in self.pages if page.marker is not None}


def _same_file_or_both_photos(previous: PageReading, page: PageReading, files) -> bool:
    if previous.file_index == page.file_index:
        return True
    return not files[previous.file_index].is_pdf and not files[page.file_index].is_pdf


def _carries_on(previous: PageReading, page: PageReading) -> bool:
    """`page` says "Page N+1" after a page that says "Page N"."""
    if page.marker is None or previous.marker is None:
        return False
    return page.marker == previous.marker + 1


def continues(document: GroupedDocument, page: PageReading, files: list[BatchFile]) -> bool:
    """True if `page` belongs to `document` (the rules in the module docstring)."""
    previous = document.pages[-1]

    # Rules 1 and 2.
    if not _same_file_or_both_photos(previous, page, files):
        return False
    if not page.readable or not document.readable:
        return False

    # Rule 3: an NOA page.
    if page.doc_type in NOA_PAGE_TYPES:
        if not document.is_noa:
            return False
        if page.marker in document.markers:
            return False
        if _carries_on(previous, page):
            return True
        years = document.years
        if page.tax_year is not None and years and page.tax_year not in years:
            return False
        if page.page_role == PageRole.FIRST_PAGE and document.has_first_page:
            return False
        return True

    # Rule 4: no NOA signs, but "Page N" carries on from the NOA's last page.
    if document.is_noa:
        unrecognised = page.doc_type == PageType.OTHER or (
            page.doc_type == PageType.OTHER_CRA and page.looks_like in (None, MODEL_NOT_NOA)
        )
        return unrecognised and _carries_on(previous, page)

    # Rule 5: the same kind of non-NOA document, and "Page N" carries on.
    return page.doc_type == document.doc_type and _carries_on(previous, page)


def group_pages(pages: list[PageReading], files: list[BatchFile]) -> list[GroupedDocument]:
    """Pages in upload order -> documents, in the order their first page was uploaded."""
    documents: list[GroupedDocument] = []
    open_document: GroupedDocument | None = None  # the last readable document
    for page in pages:
        if not page.readable:
            documents.append(GroupedDocument(pages=[page]))  # rule 2: on its own
            continue
        if open_document is not None and continues(open_document, page, files):
            open_document.pages.append(page)
        else:
            open_document = GroupedDocument(pages=[page])
            documents.append(open_document)
    return documents
