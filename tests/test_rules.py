"""
Tests for the rules (rules.py) through the text-layer backend, on generated documents and on
CRA's public sample (when it's present locally in reference/).
"""

import random
from pathlib import Path

import pymupdf
import pytest

from lintel.generator import negatives
from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.noa import NoaSpec, build_noa
from lintel.generator.stamp import save_pdf
from lintel.verification.contract import DocumentClass, Issue
from lintel.verification.decide import verify_document
from lintel.verification.rules import (
    PageText,
    Word,
    find_page_marker,
    find_tax_year_on_page,
    guess_looks_like,
)
from lintel.verification.text_layer import NoTextLayerError, TextLayerVerifier

CRA_SAMPLE = Path(__file__).parent.parent / "reference" / "cra-sample-noa.pdf"


@pytest.fixture
def rng():
    return random.Random(1)


@pytest.fixture
def fake():
    return make_faker(1)


def check(path: Path, accepted=frozenset({2024})):
    return verify_document(TextLayerVerifier(), [path], accepted)


def save(document, tmp_path, name="doc.pdf") -> Path:
    path = tmp_path / name
    save_pdf(document, path)
    return path


def noa(rng, fake, tmp_path, name="noa.pdf", **spec_changes) -> Path:
    fields = dict(tax_year=2024, person=make_person(fake, rng), page_count=2)
    fields.update(spec_changes)
    return save(build_noa(NoaSpec(**fields), rng), tmp_path, name)


# ---------------------------------------------------------------------------
# Single-page rules on hand-made word lists
# ---------------------------------------------------------------------------


def page_of(words, lines=(), height=792.0):
    return PageText(position=1, words=words, lines=list(lines), width=612.0, height=height)


def test_tax_year_is_read_from_the_same_row_not_the_next_line():
    # Text order puts "Date issued" between the label and its value (finding 14).
    words = [
        Word("Tax", 310, 110, 327, 121),
        Word("year", 330, 110, 350, 121),
        Word("Date", 310, 132, 331, 143),
        Word("issued", 334, 132, 365, 143),
        Word("2025", 490, 132, 512, 143),  # date-issued year, on the row below
        Word("2024", 453, 110, 475, 121),  # the tax year, same row as the label
    ]
    assert find_tax_year_on_page(page_of(words)) == 2024


def test_tax_assessment_heading_is_not_the_label():
    words = [
        Word("Tax", 64, 183, 92, 201),
        Word("assessment", 95, 183, 180, 201),
        Word("2024", 200, 183, 222, 201),
    ]
    assert find_tax_year_on_page(page_of(words)) is None


def test_street_numbers_are_not_years():
    words = [
        Word("Tax", 310, 110, 327, 121),
        Word("year", 330, 110, 350, 121),
        Word("1234", 453, 110, 475, 121),
    ]
    assert find_tax_year_on_page(page_of(words)) is None


def test_page_marker_only_counts_at_the_top():
    top = [Word("Page", 515, 22, 538, 33), Word("3", 541, 22, 547, 33)]
    body = [Word("page", 100, 400, 120, 411), Word("2", 123, 400, 128, 411)]
    assert find_page_marker(page_of(top)) == 3
    assert find_page_marker(page_of(body)) is None


# ---------------------------------------------------------------------------
# CRA's public sample (local only; skipped when absent)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not CRA_SAMPLE.exists(), reason="reference/cra-sample-noa.pdf not present")
def test_cra_sample():
    result = check(CRA_SAMPLE)
    assert result.document_class == DocumentClass.NOA
    assert result.tax_year == 2024
    assert result.noa_pages == [1, 2]
    assert result.complete is True
    assert result.issues == []


# ---------------------------------------------------------------------------
# Generated NOAs and reassessments
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("page_count", [2, 3, 4])
@pytest.mark.parametrize("reassessment", [False, True])
def test_generated_notices_pass(rng, fake, tmp_path, page_count, reassessment):
    path = noa(
        rng,
        fake,
        tmp_path,
        page_count=page_count,
        reassessment=reassessment,
        person=make_person(fake, rng, year_like_street_number=True),
    )
    result = check(path)
    expected = DocumentClass.REASSESSMENT if reassessment else DocumentClass.NOA
    assert result.document_class == expected
    assert result.tax_year == 2024
    assert result.noa_pages == list(range(1, page_count + 1))
    assert result.issues == []


def test_more_information_page_without_a_year_still_belongs(rng, fake, tmp_path):
    result = check(noa(rng, fake, tmp_path, page_count=4))
    assert result.page_years[-1] is None  # page 4 prints no year...
    assert 4 in result.noa_pages  # ...but continues the "Page N" sequence


def test_wrong_year(rng, fake, tmp_path):
    result = check(noa(rng, fake, tmp_path, tax_year=2021))
    assert result.tax_year == 2021
    assert result.issues == [Issue.WRONG_YEAR]


def test_page_one_only_is_incomplete(rng, fake, tmp_path):
    result = check(noa(rng, fake, tmp_path, page_count=3, drop_pages=[2, 3]))
    assert result.document_class == DocumentClass.NOA
    assert result.issues == [Issue.MISSING_PAGES]


def test_missing_summary_page_is_incomplete(rng, fake, tmp_path):
    # Pages 1 and 3 of 3: no line 23600, and a gap in the page numbers.
    result = check(noa(rng, fake, tmp_path, page_count=3, drop_pages=[2]))
    assert result.issues == [Issue.MISSING_PAGES]


def test_summary_page_alone_is_an_incomplete_noa(rng, fake, tmp_path):
    # Page 2 by itself: recognised as an NOA (heading + tax-year row), but page 1 is missing.
    result = check(noa(rng, fake, tmp_path, page_count=2, drop_pages=[1]))
    assert result.document_class == DocumentClass.NOA
    assert result.issues == [Issue.MISSING_PAGES]


def test_pages_from_two_years_are_flagged(rng, fake, tmp_path):
    first = pymupdf.open(noa(rng, fake, tmp_path, "a.pdf", tax_year=2024))
    second = pymupdf.open(noa(rng, fake, tmp_path, "b.pdf", tax_year=2023))
    first.delete_page(1)  # keep page 1 of the 2024 notice
    second.delete_page(0)  # keep page 2 of the 2023 notice
    first.insert_pdf(second)
    result = check(save(first, tmp_path, "mixed.pdf"))
    assert Issue.MIXED_YEARS in result.issues


def test_multi_document_pdf_flags_extra_pages(rng, fake, tmp_path):
    combined = pymupdf.open(noa(rng, fake, tmp_path))
    combined.insert_pdf(negatives.build_invoice(rng, fake))
    result = check(save(combined, tmp_path, "combined.pdf"))
    assert result.noa_pages == [1, 2]
    assert result.page_count == 3
    assert result.issues == [Issue.EXTRA_PAGES]  # accepted, caseworker is told


# ---------------------------------------------------------------------------
# Hard negatives
# ---------------------------------------------------------------------------


def test_gst_hst_notice_titled_notice_of_assessment_is_not_an_noa(rng, fake, tmp_path):
    # The trap for a title-only rule: same title, but no tax-year row or income-tax wording.
    result = check(save(negatives.build_gst_noa_trap(rng, make_person(fake, rng)), tmp_path))
    assert result.document_class == DocumentClass.OTHER_CRA
    assert result.looks_like == "GST/HST notice"
    assert result.issues == [Issue.NOT_NOA]


@pytest.mark.parametrize(
    "builder, looks_like",
    [
        (lambda rng, fake, p: negatives.build_t4(rng, p, 2024, fake), "T4 slip"),
        (lambda rng, fake, p: negatives.build_t1_page(rng, p, 2024), "T1 income tax return"),
        (lambda rng, fake, p: negatives.build_gst_credit_notice(rng, p, 2024), "GST/HST notice"),
        (
            lambda rng, fake, p: negatives.build_ccb_notice(rng, p, 2024),
            "Canada child benefit notice",
        ),
    ],
)
def test_other_cra_documents(rng, fake, tmp_path, builder, looks_like):
    result = check(save(builder(rng, fake, make_person(fake, rng)), tmp_path))
    assert result.document_class == DocumentClass.OTHER_CRA
    assert result.looks_like == looks_like
    assert result.issues == [Issue.NOT_NOA]


def test_agency_letter_asking_for_an_noa_is_not_one(rng, fake, tmp_path):
    letter = negatives.build_agency_letter(rng, make_person(fake, rng), 2026, fake)
    result = check(save(letter, tmp_path))
    assert result.document_class == DocumentClass.OTHER
    assert result.looks_like is None  # not "T1 return", though it mentions the tax return
    assert result.issues == [Issue.NOT_NOA]


def test_a_proof_of_income_statement_is_named_and_is_not_an_noa(rng, fake, tmp_path):
    """Decision 78: the rules name it, so the batch can put it in slot P. In an NOA slot it gets
    the usual "not an NOA" warning, naming what it looks like."""
    statement = negatives.build_proof_of_income(rng, make_person(fake, rng), 2025)
    result = check(save(statement, tmp_path), accepted=frozenset({2025}))
    assert result.document_class == DocumentClass.OTHER_CRA
    assert result.looks_like == "Proof of Income Statement"
    assert result.issues == [Issue.NOT_NOA]


def test_a_letter_asking_for_a_proof_of_income_statement_is_not_one():
    letter = page_of(
        [],
        lines=[
            "Dear Pat Example,",
            "Please send your Notice of Assessment or Proof of Income Statement for 2025.",
            "Sincerely,",
        ],
    )
    assert guess_looks_like([letter]) is None
    statement = page_of([], lines=["Proof of Income Statement", "Tax year 2025"])
    assert guess_looks_like([statement]) == "Proof of Income Statement"


@pytest.mark.parametrize("builder", [negatives.build_letter, negatives.build_invoice])
def test_easy_negatives(rng, fake, tmp_path, builder):
    result = check(save(builder(rng, fake), tmp_path))
    assert result.issues == [Issue.NOT_NOA]


def test_blank_pdf_has_no_text_layer(rng, tmp_path):
    with pytest.raises(NoTextLayerError):
        TextLayerVerifier().check([save(negatives.build_blank(rng), tmp_path)])


def test_image_file_is_not_for_the_text_layer(tmp_path):
    with pytest.raises(NoTextLayerError):
        TextLayerVerifier().check([tmp_path / "photo.jpg"])


def test_pages_uploaded_out_of_order_are_still_complete(rng, fake, tmp_path):
    # Decision row 33: completeness doesn't depend on upload order.
    document = pymupdf.open(noa(rng, fake, tmp_path, page_count=3))
    document.select([2, 0, 1])  # pages 3, 1, 2
    result = check(save(document, tmp_path, "shuffled.pdf"))
    assert result.complete is True
    assert result.issues == []
