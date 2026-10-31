"""
Invented people, addresses, dates and amounts for synthetic documents (guardrail 2).

Everything comes from Faker's Canadian locale or a seeded random generator. No real person's
data, and nothing copied from a real NOA.
"""

import random
from dataclasses import dataclass
from datetime import date, timedelta

from faker import Faker

PROVINCES = {
    "ON": "Ontario",
    "AB": "Alberta",
    "SK": "Saskatchewan",
    "BC": "British Columbia",
}


@dataclass
class Person:
    name: str
    street: str
    city: str
    province_code: str
    postal_code: str

    @property
    def province(self) -> str:
        return PROVINCES[self.province_code]

    def address_lines(self) -> list[str]:
        """Upper-case, like the address block on a notice."""
        return [
            self.name.upper(),
            self.street.upper(),
            f"{self.city.upper()} {self.province_code}  {self.postal_code}",
        ]


def make_faker(seed: int) -> Faker:
    fake = Faker("en_CA")
    fake.seed_instance(seed)
    return fake


def make_person(fake: Faker, rng: random.Random, year_like_street_number: bool = False) -> Person:
    """
    A made-up person. With year_like_street_number, the street number looks like a tax year
    (e.g. "2023 Maple Ave"): a confuser for any rule that grabs the first year-like number.
    """
    province_code = rng.choice(list(PROVINCES))
    street = fake.street_address()
    if year_like_street_number:
        street_name = street.split(" ", 1)[1] if " " in street else street
        street = f"{rng.randint(2019, 2026)} {street_name}"
    try:
        postal_code = fake.postalcode_in_province(province_code)
    except Exception:
        postal_code = fake.postalcode()
    if len(postal_code) == 6:
        postal_code = f"{postal_code[:3]} {postal_code[3:]}"  # "S9K7C1" -> "S9K 7C1"
    return Person(
        name=fake.name(),
        street=street,
        city=fake.city(),
        province_code=province_code,
        postal_code=postal_code,
    )


def masked_sin(rng: random.Random) -> str:
    """A masked social insurance number: 'XXX XXX XXX' or 'XXX XX4 812' (random digits)."""
    if rng.random() < 0.5:
        return "XXX XXX XXX"
    return f"XXX XX{rng.randint(0, 9)} {rng.randint(100, 999)}"


def date_issued(rng: random.Random, tax_year: int, reassessment: bool) -> str:
    """
    When the notice was issued. NOAs come out in the spring after the tax year; reassessments can
    come years later (finding 21). The year here is a confuser: it is never the tax year.
    """
    if reassessment:
        issued_year = tax_year + rng.choice([1, 1, 2, 3, 5, 8])
    else:
        issued_year = tax_year + 1
    start = date(issued_year, 2, 20)
    issued = start + timedelta(days=rng.randint(0, 120))
    return issued.strftime("%b %d, %Y").replace(" 0", " ")  # "Mar 3, 2025"


def money(rng: random.Random, low: int, high: int) -> int:
    return rng.randint(low, high)


def fmt_money(amount: int | float, cents: bool = False) -> str:
    return f"{amount:,.2f}" if cents else f"{amount:,.0f}"


def reference_number(rng: random.Random) -> str:
    return f"{rng.randint(0, 9_999_999):07d}"
