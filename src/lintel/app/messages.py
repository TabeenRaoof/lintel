"""
The applicant's warning messages: one per issue code (decision 11).

DRAFTS for Tabeen to edit. Each starts from the spec's generic wording: "Please upload your Notice
of Assessment or Notice of Reassessment for tax year [required year]. Make sure the scan is clear
and captures the whole document." Plain language, no jargon, one action per message.

Caseworker-only issues get a short label instead (they're never shown to the applicant).
"""

from lintel.verification.contract import Issue

GENERIC = (
    "Please upload your Notice of Assessment or Notice of Reassessment for tax year {required}. "
    "Make sure the scan is clear and captures the whole document."
)

APPLICANT_MESSAGES = {
    Issue.NOT_NOA: (
        "This doesn't look like a Notice of Assessment{looks_like}. Please upload your Notice of "
        "Assessment or Notice of Reassessment for tax year {required}."
    ),
    Issue.WRONG_YEAR: (
        "This Notice of Assessment is for tax year {found}, but this spot needs tax year "
        "{required}. Please upload the one for {required}."
    ),
    Issue.YEAR_NOT_FOUND: (
        "We couldn't find the tax year on this document. Please make sure the whole first page is "
        'visible, including the "Tax year" box at the top right.'
    ),
    Issue.MIXED_YEARS: (
        "These pages seem to come from more than one tax year. Please upload only the pages of "
        "your Notice of Assessment for tax year {required}."
    ),
    Issue.MISSING_PAGES: (
        "Some pages seem to be missing. Please upload every page of your Notice of Assessment "
        "(usually 2 to 4 pages)."
    ),
    Issue.UNREADABLE: (
        "We couldn't read this clearly. Please take the photo again in good light, with the page "
        "flat, in focus, and fully in view."
    ),
}

CASEWORKER_LABELS = {
    Issue.NOT_NOA: "Not an NOA",
    Issue.WRONG_YEAR: "Wrong tax year",
    Issue.YEAR_NOT_FOUND: "Tax year not found",
    Issue.MIXED_YEARS: "Pages from different tax years",
    Issue.MISSING_PAGES: "Pages missing (page 1, line 23600, or a gap)",
    Issue.UNREADABLE: "Unreadable (blurry or dark)",
    Issue.YEAR_MISMATCH: "Tax-year box and body sentence disagree",
    Issue.EXTRA_PAGES: "File also contains non-NOA pages",
    Issue.CHECK_FAILED: "Automatic check failed; review manually",
    Issue.MODEL_ONLY_NOA: "Only the model saw an NOA; the text check found no NOA page",
    Issue.SECOND_OPINION_DOUBT: "A second model doubts this is an NOA",
}


def _years_text(years: list[int]) -> str:
    """[2025] -> "2025"; [2025, 2023] -> "2025 (or 2023)"."""
    if not years:
        return "the required year"
    preferred, *others = years
    return f"{preferred} (or {', '.join(map(str, others))})" if others else str(preferred)


def applicant_message(
    issue: Issue, required_years: list[int], found_year: int | None, looks_like: str | None
) -> str:
    template = APPLICANT_MESSAGES.get(issue, GENERIC)
    return template.format(
        required=_years_text(required_years),
        found=found_year if found_year is not None else "another year",
        looks_like=f"; it looks like a {looks_like}" if looks_like else "",
    )
