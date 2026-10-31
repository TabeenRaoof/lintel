"""
Synthetic Notices of Assessment and Reassessment.

The layout follows CRA's public sample NOA and the reassessment found online (decisions 14-21):
a "Notice details" box with "Tax year" at the top right of most pages, the title and the
"We assessed your ..." sentence on page 1, the summary with line 23600 on page 2, and optional
extra pages. The header is a placeholder: no Government of Canada or CRA marks (guardrail 9).

Year confusers are built in: the "Date issued" year, an RRSP deduction limit for the next year,
and (sometimes) a street number that looks like a year.
"""

import random
from dataclasses import dataclass, field

import pymupdf

from lintel.generator.drawing import Sheet
from lintel.generator.fake_data import (
    Person,
    date_issued,
    fmt_money,
    masked_sin,
    money,
    reference_number,
)


@dataclass
class NoaSpec:
    tax_year: int
    person: Person
    reassessment: bool = False
    page_count: int = 2  # 2 to 4; more complex returns make longer notices
    drop_pages: list[int] = field(default_factory=list)  # 1-based pages removed afterwards
    tags: list[str] = field(default_factory=list)  # filled in while building (confusers)


def _header(sheet: Sheet, page_number: int, show_reference: bool):
    # Placeholder header: a grey block where a logo would be, and an invented agency name.
    sheet.box(50, 26, 78, 42, width=0, fill=(0.35, 0.35, 0.35))
    sheet.text(84, 33, "Sample Revenue Agency", size=8, style="bold")
    sheet.text(84, 42, "Specimen notice", size=6.5)
    sheet.text(515, 34, f"Page {page_number}", size=10)
    if show_reference:
        sheet.text(520, 48, reference_number(sheet.rng), size=6.5)


def _notice_details(sheet: Sheet, sin: str, tax_year: int, issued: str | None):
    sheet.text(310, 92, "Notice details", size=15, style="bold")
    sheet.line(305, 100, 548, 100, width=1.0)

    rows = [("Social insurance number", sin), ("Tax year", str(tax_year))]
    if issued:
        rows.append(("Date issued", issued))

    # The gap between label and value varies a little from document to document.
    value_x = 450 + sheet.rng.uniform(-8, 8)
    y = 116
    for label, value in rows:
        sheet.text(310, y, label, size=9, style="bold")
        sheet.text(value_x, y, value, size=9.5)
        sheet.line(305, y + 8, 548, y + 8)
        y += 22


def _address(sheet: Sheet, person: Person, x: float, y: float):
    sheet.lines_of_text(x, y, person.address_lines(), size=9, leading=11, style="mono")


def _page_one(sheet: Sheet, spec: NoaSpec, sin: str, issued: str):
    _header(sheet, 1, show_reference=True)
    tax_centre = f"{sheet.rng.choice(['NORTHFIELD', 'LAKEVIEW', 'RIVERTON'])} ON P0P 0P0"
    sheet.text(50, 70, tax_centre, size=6.5)
    _notice_details(sheet, sin, spec.tax_year, issued)
    _address(sheet, spec.person, 50, 178)

    title = "Notice of reassessment" if spec.reassessment else "Notice of assessment"
    sheet.text(50, 335, title, size=18, style="bold")

    verb = "reassessed" if spec.reassessment else "assessed"
    tail = "recalculated" if spec.reassessment else "calculated"
    outcome_kind = sheet.rng.choice(["refund", "owing", "zero"])
    amount = fmt_money(money(sheet.rng, 50, 4000), cents=True)
    outcome = {
        "refund": f"You have a refund of ${amount}.",
        "owing": f"You have a balance owing of ${amount}.",
        "zero": "Your balance is $0.00.",
    }[outcome_kind]

    y = sheet.lines_of_text(
        50,
        362,
        [
            f"We {verb} your {spec.tax_year} income tax and benefit return and {tail} your "
            "balance.",
            outcome,
        ],
        size=9.5,
        leading=20,
    )
    if spec.reassessment and sheet.rng.random() < 0.5:
        sheet.text(50, y, "We also reassessed one or more other tax returns for you.", size=9.5)

    sheet.lines_of_text(
        50,
        450,
        ["Thank you,", "", "A. Sample", "Commissioner of Revenue (Specimen)"],
        size=9.5,
        leading=12,
    )

    # Account summary box at the bottom.
    sheet.box(78, 600, 548, 700)
    sheet.text(100, 625, "Account summary", size=13, style="bold")
    label = {"refund": "Refund:", "owing": "Balance owing:", "zero": "Balance:"}[outcome_kind]
    sheet.text(100, 648, "Your balance from this notice is shown below.", size=9)
    sheet.text(100, 678, label, size=10, style="bold")
    sheet.text(200, 678, f"${amount}" if outcome_kind != "zero" else "$0.00", size=10)

    # The form code appears on CRA's sample NOA; unknown for reassessments, so left off those.
    if not spec.reassessment:
        sheet.text(50, 760, "T451 E (19)X", size=7)


def _summary_page(sheet: Sheet, spec: NoaSpec, sin: str):
    rng = sheet.rng
    _header(sheet, 2, show_reference=False)
    _notice_details(sheet, sin, spec.tax_year, issued=None)
    _address(sheet, spec.person, 62, 125)

    heading = "Tax reassessment" if spec.reassessment else "Tax assessment"
    sheet.text(62, 250, heading, size=15, style="bold")
    sheet.lines_of_text(
        62,
        275,
        [
            "We calculated your taxes using the amounts below. The following summary is based on",
            "the information we have or you gave us.",
        ],
        size=9,
    )

    sheet.text(62, 330, "Summary", size=12, style="bold")
    sheet.line(62, 338, 548, 338, width=1.0)
    sheet.text(62, 354, "Line", size=8.5, style="bold")
    sheet.text(100, 354, "Description", size=8.5, style="bold")
    if spec.reassessment:
        sheet.text_right(395, 354, "$ Last assessment", size=8.5, style="bold")
    sheet.text_right(490, 354, "$ Final amount", size=8.5, style="bold")
    sheet.text(510, 354, "CR/DR", size=8.5, style="bold")
    sheet.line(62, 360, 548, 360)

    # Made-up but internally plausible amounts.
    total = money(rng, 8_000, 140_000)
    deductions = money(rng, 0, total // 10)
    net = total - deductions
    federal_credits = money(rng, 1_500, 3_000)
    provincial_credits = money(rng, 500, 1_800)
    federal_tax = max(0, int(net * 0.12) - federal_credits)
    provincial_tax = max(0, int(net * 0.05) - provincial_credits)
    payable = federal_tax + provincial_tax
    deducted = max(0, payable + money(rng, -1_500, 1_500))
    balance = payable - deducted

    province = spec.person.province
    rows = [
        ("15000", "Total income", total),
        ("", "Deductions from total income", deductions),
        ("23600", "Net income", net),
        ("26000", "Taxable income", net),
        ("35000", "Total federal non-refundable tax credits", federal_credits),
        ("61500", f"Total {province} non-refundable tax credits", provincial_credits),
        ("42000", "Net federal tax", federal_tax),
        ("42800", f"Net {province} tax", provincial_tax),
        ("43500", "Total payable", payable),
        ("43700", "Total income tax deducted", deducted),
        ("48200", "Total credits", deducted),
    ]
    y = 375
    for line_number, description, amount in rows:
        sheet.text(62, y, line_number, size=8.5)
        sheet.text(100, y, description, size=8.5)
        if spec.reassessment:
            previous = max(0, amount + money(rng, -500, 500)) if amount else 0
            sheet.text_right(395, y, fmt_money(previous), size=8.5)
        sheet.text_right(490, y, fmt_money(amount), size=8.5)
        y += 15

    label = (
        "Balance from this reassessment" if spec.reassessment else "Balance from this assessment"
    )
    sheet.text(100, y + 4, label, size=8.5, style="bold")
    sheet.text_right(490, y + 4, fmt_money(abs(balance)), size=8.5, style="bold")
    sheet.text(515, y + 4, "DR" if balance > 0 else "CR", size=8.5, style="bold")


def _third_page(sheet: Sheet, spec: NoaSpec, sin: str):
    _header(sheet, 3, show_reference=True)
    _notice_details(sheet, sin, spec.tax_year, issued=None)
    _address(sheet, spec.person, 62, 125)

    if spec.reassessment:
        sheet.text(
            62, 250, "Explanation of changes and other important information", size=12, style="bold"
        )
        sheet.lines_of_text(
            62,
            275,
            [
                "We changed your return based on the information you gave us.",
                "",
                "If you have questions about your reassessment, call the number on this notice.",
            ],
            size=9,
        )
    else:
        # The RRSP limit is for the NEXT year: a year confuser printed on an NOA page.
        limit_year = spec.tax_year + 1
        limit = fmt_money(money(sheet.rng, 2_000, 31_000))
        sheet.text(62, 250, "RRSP deduction limit statement", size=12, style="bold")
        sheet.lines_of_text(
            62,
            275,
            [
                f"Your RRSP deduction limit for {limit_year} is ${limit}.",
                f"Unused RRSP contributions available to deduct for {limit_year}: $0",
                "Keep this page for your records.",
            ],
            size=9,
        )
        spec.tags.append("confuser:rrsp_year")


def _more_information_page(sheet: Sheet, page_number: int):
    # No "Notice details" box and no year: the page belongs to the NOA only through "Page N".
    _header(sheet, page_number, show_reference=False)
    sheet.text(62, 95, "More information", size=14, style="bold")
    sections = [
        ("If you move", ["Let us know your new address as soon as possible."]),
        (
            "If you want to register a formal dispute",
            ["You have 90 days from the date of this notice to register your dispute."],
        ),
        (
            "Definitions",
            ["DR (debit) is the amount you owe us and CR (credit) is the amount we owe you."],
        ),
        (
            "How do you pay?",
            ["Online or by phone using your financial institution's services, or in person."],
        ),
    ]
    y = 125
    for title, lines in sections:
        sheet.text(62, y, title, size=10, style="bold")
        y = sheet.lines_of_text(62, y + 16, lines, size=9) + 12


def build_noa(spec: NoaSpec, rng: random.Random) -> pymupdf.Document:
    """Draw a full notice, then remove `drop_pages` (for incomplete variants)."""
    document = pymupdf.open()
    dx, dy = rng.uniform(-6, 6), rng.uniform(-6, 6)

    sin = masked_sin(rng)
    issued = date_issued(rng, spec.tax_year, spec.reassessment)
    issued_year = int(issued[-4:])
    if issued_year - spec.tax_year >= 2:
        spec.tags.append("confuser:late_date_issued")
    if spec.person.street[:4].isdigit() and 2019 <= int(spec.person.street[:4]) <= 2026:
        spec.tags.append("confuser:street_number")

    _page_one(Sheet(document, rng, dx, dy), spec, sin, issued)
    _summary_page(Sheet(document, rng, dx, dy), spec, sin)
    if spec.page_count >= 3:
        _third_page(Sheet(document, rng, dx, dy), spec, sin)
    if spec.page_count >= 4:
        _more_information_page(Sheet(document, rng, dx, dy), 4)

    # Remove pages from the end first so the earlier page numbers stay valid.
    for page_number in sorted(spec.drop_pages, reverse=True):
        document.delete_page(page_number - 1)

    return document
