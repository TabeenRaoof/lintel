"""
Synthetic negatives: documents that are NOT an NOA.

Hard negatives look like they could fool a careless check:
  - T4 slip, a page of a T1 return (it even has line 23600), a GST/HST credit notice,
    a Canada child benefit notice (both mention "income tax and benefit return"),
  - a GST/HST notice titled "Notice of assessment" (plausible layout: business number and
    reporting period instead of a tax year), the trap for a title-only rule,
  - a housing agency letter asking for the NOA (it mentions "Notice of Assessment").
Easy negatives: a blank page, a letter, an invoice. (Photos of non-documents are made in
render.py.)
Also a Proof of Income Statement: not an NOA, but the batch puts it in its own optional slot
(decision 78), so the batch demo has one (photo_demo.py, G02).

Every page is created with Sheet, so every page is stamped (guardrail 4).
"""

import random

import pymupdf
from faker import Faker

from lintel.generator.drawing import Sheet
from lintel.generator.fake_data import Person, fmt_money, masked_sin, money


def _sheet(document, rng) -> Sheet:
    return Sheet(document, rng, rng.uniform(-6, 6), rng.uniform(-6, 6))


def _placeholder_header(sheet: Sheet, name: str = "Sample Revenue Agency"):
    sheet.box(50, 26, 78, 42, width=0, fill=(0.35, 0.35, 0.35))
    sheet.text(84, 33, name, size=8, style="bold")


def build_t4(rng: random.Random, person: Person, year: int, fake: Faker) -> pymupdf.Document:
    document = pymupdf.open()
    sheet = _sheet(document, rng)
    _placeholder_header(sheet)
    sheet.text(50, 95, "T4", size=28, style="bold")
    sheet.text(105, 88, "Statement of Remuneration Paid", size=14, style="bold")
    sheet.text(105, 102, "Specimen slip", size=8)
    sheet.box(430, 70, 548, 105)
    sheet.text(438, 82, "Year", size=7)
    sheet.text(470, 98, str(year), size=14, style="bold")

    sheet.box(50, 120, 300, 180)
    sheet.text(56, 132, "Employer's name", size=7)
    sheet.text(56, 150, fake.company(), size=10)

    boxes = [
        ("14", "Employment income", money(rng, 20_000, 120_000)),
        ("16", "Employee's CPP contributions", money(rng, 500, 4_000)),
        ("18", "Employee's EI premiums", money(rng, 200, 1_100)),
        ("22", "Income tax deducted", money(rng, 1_000, 30_000)),
        ("24", "EI insurable earnings", money(rng, 20_000, 65_000)),
        ("26", "CPP pensionable earnings", money(rng, 20_000, 70_000)),
    ]
    y = 120
    for number, label, amount in boxes:
        sheet.box(320, y, 548, y + 32)
        sheet.text(326, y + 11, f"{number}  {label}", size=7)
        sheet.text_right(540, y + 26, fmt_money(amount, cents=True), size=10)
        y += 36

    sheet.box(50, 200, 300, 230)
    sheet.text(56, 211, "12  Social insurance number", size=7)
    sheet.text(56, 225, masked_sin(rng), size=10)
    sheet.text(56, 250, "Employee's name and address", size=7)
    sheet.lines_of_text(56, 265, person.address_lines(), size=9, leading=11, style="mono")
    return document


def build_t1_page(rng: random.Random, person: Person, year: int) -> pymupdf.Document:
    document = pymupdf.open()
    sheet = _sheet(document, rng)
    _placeholder_header(sheet)
    sheet.text(50, 80, f"T1 {year}", size=16, style="bold")
    sheet.text(140, 80, "Income Tax and Benefit Return", size=16, style="bold")
    sheet.text(50, 110, "Identification", size=11, style="bold")
    sheet.lines_of_text(50, 128, person.address_lines(), size=9, leading=11, style="mono")

    total = money(rng, 20_000, 120_000)
    deductions = money(rng, 0, 8_000)
    rows = [
        ("Step 2 – Total income", None, None),
        ("10100", "Employment income (box 14 of all T4 slips)", total - 2_000),
        ("12100", "Interest and other investment income", 2_000),
        ("15000", "Total income", total),
        ("Step 3 – Net income", None, None),
        ("20800", "RRSP deduction", deductions),
        ("23300", "Total deductions", deductions),
        ("23600", "Net income", total - deductions),
    ]
    y = 190
    for first, description, amount in rows:
        if description is None:
            sheet.text(50, y, first, size=11, style="bold")
        else:
            sheet.text(60, y, description, size=9)
            sheet.text(400, y, first, size=9)
            sheet.text_right(540, y, fmt_money(amount, cents=True), size=9)
        y += 20
    return document


def _benefit_notice(rng, person, title, body_lines) -> pymupdf.Document:
    document = pymupdf.open()
    sheet = _sheet(document, rng)
    _placeholder_header(sheet)
    sheet.text(515, 34, "Page 1", size=10)
    sheet.text(310, 92, "Notice details", size=15, style="bold")
    sheet.line(305, 100, 548, 100, width=1.0)
    rows = [
        ("Social insurance number", masked_sin(rng)),
        ("Benefit year", f"July {rng.randint(2023, 2025)} to June {rng.randint(2024, 2026)}"),
        ("Date issued", f"Jul {rng.randint(1, 28)}, {rng.randint(2024, 2026)}"),
    ]
    y = 116
    for label, value in rows:
        sheet.text(310, y, label, size=9, style="bold")
        sheet.text(440, y, value, size=9.5)
        sheet.line(305, y + 8, 548, y + 8)
        y += 22
    sheet.lines_of_text(50, 178, person.address_lines(), size=9, leading=11, style="mono")
    sheet.text(50, 335, title, size=17, style="bold")
    sheet.lines_of_text(50, 362, body_lines, size=9.5, leading=16)
    return document


def build_gst_credit_notice(rng, person, year) -> pymupdf.Document:
    return _benefit_notice(
        rng,
        person,
        "GST/HST credit notice",
        [
            "This notice explains how we calculated your goods and services tax/harmonized",
            f"sales tax (GST/HST) credit. We used the information from your {year} income tax",
            "and benefit return.",
            f"Your annual credit is ${fmt_money(money(rng, 100, 900), cents=True)}.",
        ],
    )


def build_ccb_notice(rng, person, year) -> pymupdf.Document:
    return _benefit_notice(
        rng,
        person,
        "Canada child benefit notice",
        [
            "We calculated your Canada child benefit using your adjusted family net income",
            f"from your {year} income tax and benefit return.",
            f"Your monthly payment is ${fmt_money(money(rng, 100, 1500), cents=True)}.",
        ],
    )


def build_gst_noa_trap(rng, person) -> pymupdf.Document:
    """A GST/HST notice titled exactly "Notice of assessment": a title-only rule would accept it."""
    document = pymupdf.open()
    sheet = _sheet(document, rng)
    _placeholder_header(sheet)
    sheet.text(515, 34, "Page 1", size=10)
    sheet.text(310, 92, "Notice details", size=15, style="bold")
    sheet.line(305, 100, 548, 100, width=1.0)
    start_year = rng.randint(2023, 2025)
    rows = [
        ("Business number", f"{rng.randint(100_000_000, 999_999_999)} RT0001"),
        ("Reporting period", f"{start_year}-01-01 to {start_year}-03-31"),
        ("Date issued", f"May {rng.randint(1, 28)}, {start_year}"),
    ]
    y = 116
    for label, value in rows:
        sheet.text(310, y, label, size=9, style="bold")
        sheet.text(420, y, value, size=9.5)
        sheet.line(305, y + 8, 548, y + 8)
        y += 22
    sheet.lines_of_text(50, 178, person.address_lines(), size=9, leading=11, style="mono")
    sheet.text(50, 335, "Notice of assessment", size=18, style="bold")
    sheet.lines_of_text(
        50,
        362,
        [
            "We assessed your GST/HST return for the reporting period shown above.",
            f"Net tax: ${fmt_money(money(rng, 0, 9000), cents=True)}",
        ],
        size=9.5,
        leading=18,
    )
    return document


def build_agency_letter(rng, person, application_year, fake: Faker) -> pymupdf.Document:
    """A housing office's letter asking for the NOA: mentions the right words, but isn't one."""
    document = pymupdf.open()
    sheet = _sheet(document, rng)
    _placeholder_header(sheet, name="Sample Housing Services")
    sheet.lines_of_text(50, 90, person.address_lines(), size=9, leading=11, style="mono")
    sheet.text(50, 160, "Request for your Notice of Assessment", size=13, style="bold")
    sheet.lines_of_text(
        50,
        190,
        [
            f"Dear {person.name},",
            "",
            "To complete your housing application, please upload your Notice of Assessment",
            f"for the {application_year - 1} and {application_year - 2} tax years. It shows the "
            "net income from your",
            "income tax and benefit return. You can download it from your online tax account.",
            "",
            "Sincerely,",
            fake.name(),
            "Intake Coordinator",
        ],
        size=9.5,
        leading=14,
    )
    return document


def build_blank(rng) -> pymupdf.Document:
    document = pymupdf.open()
    _sheet(document, rng)  # just the stamp
    return document


def build_letter(rng, fake: Faker) -> pymupdf.Document:
    document = pymupdf.open()
    sheet = _sheet(document, rng)
    sheet.text(50, 60, fake.company(), size=13, style="bold")
    sheet.text(50, 75, fake.address().replace("\n", ", "), size=8)
    sheet.text(50, 120, fake.date(), size=9.5)
    y = sheet.lines_of_text(50, 150, [f"Dear {fake.name()},", ""], size=9.5, leading=14)
    for _ in range(rng.randint(3, 6)):
        words = fake.paragraph(nb_sentences=4).split()
        line, lines = [], []
        for word in words:
            if len(" ".join(line + [word])) > 90:
                lines.append(" ".join(line))
                line = []
            line.append(word)
        lines.append(" ".join(line))
        y = sheet.lines_of_text(50, y, lines + [""], size=9.5, leading=14)
    sheet.lines_of_text(50, y, ["Regards,", fake.name()], size=9.5, leading=14)
    return document


def build_invoice(rng, fake: Faker) -> pymupdf.Document:
    document = pymupdf.open()
    sheet = _sheet(document, rng)
    sheet.text(50, 60, fake.company(), size=14, style="bold")
    sheet.text(400, 60, "INVOICE", size=18, style="bold")
    sheet.text(400, 80, f"Invoice # {rng.randint(1000, 99999)}", size=9)
    sheet.text(400, 94, f"Date: {fake.date()}", size=9)
    sheet.text(50, 120, "Bill to:", size=9, style="bold")
    sheet.lines_of_text(50, 134, fake.address().split("\n"), size=9, leading=12)
    sheet.line(50, 200, 548, 200)
    sheet.text(50, 214, "Description", size=9, style="bold")
    sheet.text_right(540, 214, "Amount", size=9, style="bold")
    sheet.line(50, 220, 548, 220)
    y, total = 236, 0.0
    for _ in range(rng.randint(3, 9)):
        amount = rng.randint(1000, 90000) / 100
        total += amount
        sheet.text(50, y, fake.bs().capitalize(), size=9)
        sheet.text_right(540, y, fmt_money(amount, cents=True), size=9)
        y += 16
    sheet.line(50, y, 548, y)
    sheet.text(400, y + 16, "Total", size=10, style="bold")
    sheet.text_right(540, y + 16, fmt_money(total, cents=True), size=10, style="bold")
    return document


def build_proof_of_income(rng, person, year) -> pymupdf.Document:
    """
    A Proof of Income Statement for one tax year, on an invented layout like every other page
    here: the placeholder header, the title, the tax year, the address and a few income lines.
    Nothing an NOA has (its title, its "Tax assessment" heading, "We assessed your..."), so the
    rules call it a Proof of Income Statement and never an NOA.
    """
    document = pymupdf.open()
    sheet = _sheet(document, rng)
    _placeholder_header(sheet)
    sheet.text(515, 34, "Page 1", size=10)
    sheet.text(50, 92, "Proof of Income Statement", size=17, style="bold")
    sheet.line(305, 100, 548, 100, width=1.0)
    rows = [
        ("Social insurance number", masked_sin(rng)),
        ("Tax year", str(year)),
        ("Printed on", f"Oct {rng.randint(1, 28)}, {year + 1}"),
    ]
    y = 116
    for label, value in rows:
        sheet.text(310, y, label, size=9, style="bold")
        sheet.text(440, y, value, size=9.5)
        sheet.line(305, y + 8, 548, y + 8)
        y += 22
    sheet.lines_of_text(50, 178, person.address_lines(), size=9, leading=11, style="mono")
    sheet.lines_of_text(
        50,
        262,
        ["This statement lists the income amounts on file for the tax year shown above."],
        size=9.5,
        leading=16,
    )
    total = money(rng, 22_000, 95_000)
    net = total - money(rng, 0, 6_000)
    taxable = net - money(rng, 0, 2_000)
    sheet.text(50, 300, "Line", size=9, style="bold")
    sheet.text(110, 300, "Description", size=9, style="bold")
    sheet.text_right(540, 300, "Amount", size=9, style="bold")
    sheet.line(50, 306, 548, 306)
    y = 322
    for line, label, amount in [
        ("15000", "Total income", total),
        ("23600", "Net income", net),
        ("26000", "Taxable income", taxable),
    ]:
        sheet.text(50, y, line, size=9.5)
        sheet.text(110, y, label, size=9.5)
        sheet.text_right(540, y, fmt_money(amount, cents=True), size=9.5)
        y += 18
    return document
