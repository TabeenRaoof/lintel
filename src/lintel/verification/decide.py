"""
The judgment step: from what a backend observed to what is wrong.

Every backend's CheckResult passes through decide_issues(). This is the only place that decides
which issues an upload has, and therefore which warning an applicant sees. Keeping it in one
function means:
  - every backend (rules, small model, large model) is judged by exactly the same rules,
  - the evaluation measures the same decisions the app makes,
  - the rules can be read, tested and defended in one place.

verify_document() is the single entry point the app and the evaluation call. It times the
check, turns any crash into a flagged result instead of an error page, and then decides issues.
"""

import time
from pathlib import Path

from lintel.verification.contract import (
    NOA_CLASSES,
    CheckResult,
    DocumentClass,
    Issue,
    Source,
    Verifier,
)


def decide_issues(result: CheckResult, accepted_years: set[int] | frozenset[int]) -> CheckResult:
    """
    Fill in result.accepted_years, result.year_ok and result.issues from the observations.

    The order of the checks matters. Some answers make the later checks meaningless: if the file
    is a T4 slip, its tax year and page count don't matter, so we stop early with one clear issue
    instead of a confusing list.

    The result is updated in place and also returned, so callers can write
    `result = decide_issues(result, years)`.
    """
    result.accepted_years = sorted(accepted_years)
    result.year_ok = None
    issues: list[Issue] = []

    # --- Stop early: we couldn't check it at all ---
    # Either the checker crashed (error is set) or it returned no answer for the document type.
    # Both are OUR failure, so the applicant gets no warning; the caseworker gets a flag.
    if result.error is not None or result.document_class is None:
        result.issues = [Issue.CHECK_FAILED]
        return result

    # --- Stop early: too unreadable to tell what it is ---
    if result.document_class == DocumentClass.UNREADABLE:
        result.issues = [Issue.UNREADABLE]
        return result

    # --- Stop early: it's some other document ---
    # A T4 or a photo of a cat: the year and the pages don't matter.
    if result.document_class not in NOA_CLASSES:
        result.issues = [Issue.NOT_NOA]
        return result

    # From here on, the document is an NOA or a reassessment. Check everything else and collect
    # every problem, because the applicant should be able to fix them all in one go.

    # --- Tax year ---
    if result.tax_year is None:
        issues.append(Issue.YEAR_NOT_FOUND)
    elif result.tax_year in accepted_years:
        result.year_ok = True
    else:
        result.year_ok = False
        issues.append(Issue.WRONG_YEAR)

    # The "Tax year" box and the sentence "We assessed your 2024 income tax..." should agree.
    # If both were read and they don't, one of the readings is wrong (or the document is odd).
    # The applicant can't fix that, so it's a caseworker flag.
    if (
        result.tax_year is not None
        and result.body_tax_year is not None
        and result.tax_year != result.body_tax_year
    ):
        issues.append(Issue.YEAR_MISMATCH)

    # Pages that print different tax years: e.g. page 1 of the 2024 NOA plus page 2 of the 2025.
    # A set keeps one copy of each value, so two or more distinct years means a mix.
    years_printed_on_pages = {year for year in result.page_years if year is not None}
    if len(years_printed_on_pages) > 1:
        issues.append(Issue.MIXED_YEARS)

    # --- An NOA on the model's word only (decision 55, option C) ---
    # The model says NOA, but plain code found no NOA page, so nothing could check the pages
    # (completeness is "can't tell"). A model's say-so never decides alone (Build Plan finding 9),
    # but warning the applicant would be wrong when the OCR failed and the model was right (3 of
    # 11 photographed NOAs, Nov 2). So it passes, and the caseworker is asked to look.
    if result.source == Source.VLM and not result.noa_pages:
        issues.append(Issue.MODEL_ONLY_NOA)

    # --- Completeness ---
    # `is False` on purpose: None means "this backend didn't check", which must not warn anyone.
    if result.complete is False:
        issues.append(Issue.MISSING_PAGES)

    # --- Readability ---
    # A blurry photo can still be recognised as an NOA, but the caseworker needs to read the
    # numbers on it, so we still ask for a retake.
    if result.readable is False:
        issues.append(Issue.UNREADABLE)

    # --- Extra pages (multi-document PDF) ---
    # Accepted, but the caseworker is told the file holds more than the NOA.
    if result.noa_pages and result.page_count > len(result.noa_pages):
        issues.append(Issue.EXTRA_PAGES)

    result.issues = issues
    return result


def add_second_opinion(result: CheckResult, second_class: DocumentClass | None) -> CheckResult:
    """
    A second model's answer on a document the check called an NOA (decision 71: qwen3:32b on the
    page's text). It can only add a caseworker flag, never an applicant warning or a block, in
    keeping with warn, don't block: if it doubts a real notice, a person looks and the applicant
    isn't harmed. No answer (an error) adds nothing.
    """
    doubts = second_class is not None and second_class not in NOA_CLASSES
    if result.document_class in NOA_CLASSES and doubts:
        if Issue.SECOND_OPINION_DOUBT not in result.issues:
            result.issues.append(Issue.SECOND_OPINION_DOUBT)
    return result


def verify_document(
    verifier: Verifier,
    files: list[Path],
    accepted_years: set[int] | frozenset[int],
) -> CheckResult:
    """
    Check one uploaded document with one backend and decide its issues.

    Latency is measured from here, when the files are already on disk, so upload time is excluded
    (Feature Spec review note on latency).
    """
    start = time.perf_counter()

    try:
        result = verifier.check(files)
    except Exception as exc:
        # We catch every exception on purpose. This is the boundary between our app and a
        # checker that may fail in ways we can't predict (a corrupt PDF, the model server down,
        # a timeout). A failed check must become a flagged result for the caseworker, never a
        # crash in the middle of an applicant's upload.
        result = CheckResult(
            backend=verifier.name,
            error=f"{type(exc).__name__}: {exc}",
        )

    elapsed_seconds = time.perf_counter() - start
    result.latency_ms = round(elapsed_seconds * 1000)

    return decide_issues(result, accepted_years)
