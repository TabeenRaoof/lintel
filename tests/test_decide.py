"""Tests for the judgment step: observations in, issue codes out."""

from pathlib import Path

from lintel.verification.contract import (
    CheckResult,
    DocumentClass,
    Issue,
    Source,
    applicant_issues,
)
from lintel.verification.decide import add_second_opinion, decide_issues, verify_document

SLOT_2024 = {2024}


def good_noa(**changes) -> CheckResult:
    """A clean 2-page 2024 NOA. Each test changes only the field it is about."""
    fields = dict(
        backend="test",
        source=Source.TEXT_LAYER,
        document_class=DocumentClass.NOA,
        tax_year=2024,
        body_tax_year=2024,
        page_years=[2024, 2024],
        page_count=2,
        noa_pages=[1, 2],
        complete=True,
        readable=True,
    )
    fields.update(changes)
    return CheckResult(**fields)


# --- The happy paths ---


def test_good_noa_has_no_issues():
    result = decide_issues(good_noa(), SLOT_2024)
    assert result.issues == []
    assert result.year_ok is True
    assert result.accepted_years == [2024]


def test_reassessment_counts_as_an_noa():
    result = decide_issues(good_noa(document_class=DocumentClass.REASSESSMENT), SLOT_2024)
    assert result.issues == []


def test_slot_with_two_accepted_years():
    # Early-year window: slot B accepts 2025 or 2023.
    result = decide_issues(
        good_noa(tax_year=2023, body_tax_year=2023, page_years=[2023, 2023]), {2025, 2023}
    )
    assert result.issues == []
    assert result.year_ok is True


# --- Stop-early cases: one clear issue, nothing else ---


def test_other_cra_document_is_not_noa_and_year_is_ignored():
    # A T4 for 2024 is still not an NOA; we don't also complain about its pages.
    result = decide_issues(
        good_noa(document_class=DocumentClass.OTHER_CRA, looks_like="T4 slip", complete=False),
        SLOT_2024,
    )
    assert result.issues == [Issue.NOT_NOA]
    assert result.year_ok is None


def test_unreadable_document_gets_only_unreadable():
    result = decide_issues(good_noa(document_class=DocumentClass.UNREADABLE), SLOT_2024)
    assert result.issues == [Issue.UNREADABLE]


def test_missing_document_class_is_a_failed_check_not_a_warning():
    result = decide_issues(good_noa(document_class=None), SLOT_2024)
    assert result.issues == [Issue.CHECK_FAILED]
    assert applicant_issues(result) == []  # the applicant is not warned for our failure


# --- NOA checks: every problem is collected ---


def test_wrong_year():
    result = decide_issues(
        good_noa(tax_year=2021, body_tax_year=2021, page_years=[2021, 2021]), SLOT_2024
    )
    assert result.issues == [Issue.WRONG_YEAR]
    assert result.year_ok is False


def test_year_not_found():
    result = decide_issues(
        good_noa(tax_year=None, body_tax_year=None, page_years=[None, None]), SLOT_2024
    )
    assert result.issues == [Issue.YEAR_NOT_FOUND]
    assert result.year_ok is None


def test_year_box_and_body_sentence_disagree_is_caseworker_only():
    result = decide_issues(good_noa(body_tax_year=2023), SLOT_2024)
    assert result.issues == [Issue.YEAR_MISMATCH]
    assert applicant_issues(result) == []


def test_pages_from_different_years():
    result = decide_issues(good_noa(page_years=[2024, 2025]), SLOT_2024)
    assert Issue.MIXED_YEARS in result.issues


def test_page_without_a_printed_year_is_not_a_mix():
    # Page 4 of a reassessment ("More information") prints no year: that's normal.
    result = decide_issues(
        good_noa(page_years=[2024, 2024, 2024, None], page_count=4, noa_pages=[1, 2, 3, 4]),
        SLOT_2024,
    )
    assert result.issues == []


def test_incomplete():
    result = decide_issues(good_noa(complete=False), SLOT_2024)
    assert result.issues == [Issue.MISSING_PAGES]


def test_not_checked_is_not_a_warning():
    # complete=None and readable=None mean "this backend didn't check": no warning.
    result = decide_issues(good_noa(complete=None, readable=None), SLOT_2024)
    assert result.issues == []


def test_blurry_but_recognised_noa_still_asks_for_retake():
    result = decide_issues(good_noa(readable=False), SLOT_2024)
    assert result.issues == [Issue.UNREADABLE]


def test_several_problems_are_all_reported():
    result = decide_issues(
        good_noa(
            tax_year=2021, body_tax_year=2021, page_years=[2021], complete=False, readable=False
        ),
        SLOT_2024,
    )
    assert result.issues == [Issue.WRONG_YEAR, Issue.MISSING_PAGES, Issue.UNREADABLE]


def test_extra_non_noa_pages_are_caseworker_only():
    result = decide_issues(good_noa(page_count=3, noa_pages=[1, 2]), SLOT_2024)
    assert result.issues == [Issue.EXTRA_PAGES]
    assert applicant_issues(result) == []


# --- verify_document(): the entry point the app and the evaluation use ---


class CrashingVerifier:
    name = "crashes"

    def check(self, files):
        raise RuntimeError("model server unreachable")

    def describe(self):
        return {}


class FixedVerifier:
    """Returns the same observations for any file."""

    name = "fixed"

    def check(self, files):
        return good_noa(backend=self.name)

    def describe(self):
        return {}


def test_crashing_backend_becomes_a_flag_not_a_crash():
    result = verify_document(CrashingVerifier(), [Path("x.pdf")], SLOT_2024)
    assert result.issues == [Issue.CHECK_FAILED]
    assert result.backend == "crashes"
    assert "model server unreachable" in result.error
    assert result.latency_ms is not None


def test_verify_document_times_and_judges():
    result = verify_document(FixedVerifier(), [Path("x.pdf")], SLOT_2024)
    assert result.issues == []
    assert result.year_ok is True
    assert result.latency_ms is not None and result.latency_ms >= 0


# --- An NOA on the model's word only (decision 55, option C) ---


def test_a_model_noa_with_no_noa_page_found_passes_but_is_flagged():
    # The model says NOA; the rules found no NOA page, so completeness is "can't tell".
    result = decide_issues(
        good_noa(source=Source.VLM, noa_pages=[], complete=None, page_years=[None]), SLOT_2024
    )
    assert result.issues == [Issue.MODEL_ONLY_NOA]
    assert applicant_issues(result) == []  # no warning for the applicant


def test_a_model_noa_whose_pages_plain_code_found_is_not_flagged():
    assert decide_issues(good_noa(source=Source.VLM), SLOT_2024).issues == []


# --- A second opinion (decision 71) ---


def test_a_second_opinion_that_doubts_only_flags_for_the_caseworker():
    result = add_second_opinion(decide_issues(good_noa(), SLOT_2024), DocumentClass.OTHER)
    assert result.issues == [Issue.SECOND_OPINION_DOUBT]
    assert applicant_issues(result) == []  # never a warning for the applicant


def test_a_second_opinion_never_touches_a_warned_or_agreed_document():
    t4 = decide_issues(good_noa(document_class=DocumentClass.OTHER_CRA), SLOT_2024)
    assert add_second_opinion(t4, DocumentClass.OTHER).issues == [Issue.NOT_NOA]
    agreed = decide_issues(good_noa(), SLOT_2024)
    assert add_second_opinion(agreed, DocumentClass.REASSESSMENT).issues == []
    assert add_second_opinion(agreed, None).issues == []  # no answer: nothing added
