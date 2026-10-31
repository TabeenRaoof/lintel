"""
Tests for the generator's guardrails: every page stamped, no unstamped save, no official names,
and a small end-to-end dataset build.
"""

import json
import random

import pymupdf
import pytest

from lintel.evaluation.manifest import load_manifest
from lintel.generator import negatives
from lintel.generator.build import Counts, build_dataset
from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.noa import NoaSpec, build_noa
from lintel.generator.stamp import page_is_stamped, save_pdf

# Names that must never appear on a synthetic document (guardrail 9: no official marks).
FORBIDDEN = [
    "canada revenue agency",
    "agence du revenu",
    "government of canada",
    "gouvernement du canada",
]


def every_builder(rng, fake):
    person = make_person(fake, rng)
    return {
        "noa": build_noa(NoaSpec(tax_year=2024, person=person, page_count=4), rng),
        "reassessment": build_noa(
            NoaSpec(tax_year=2024, person=person, page_count=4, reassessment=True), rng
        ),
        "t4": negatives.build_t4(rng, person, 2024, fake),
        "t1": negatives.build_t1_page(rng, person, 2024),
        "gst_credit": negatives.build_gst_credit_notice(rng, person, 2024),
        "gst_noa_trap": negatives.build_gst_noa_trap(rng, person),
        "ccb": negatives.build_ccb_notice(rng, person, 2024),
        "agency_letter": negatives.build_agency_letter(rng, person, 2026, fake),
        "blank": negatives.build_blank(rng),
        "letter": negatives.build_letter(rng, fake),
        "invoice": negatives.build_invoice(rng, fake),
    }


def test_every_page_of_every_class_is_stamped():
    rng, fake = random.Random(3), make_faker(3)
    for kind, document in every_builder(rng, fake).items():
        for page in document:
            assert page_is_stamped(page), f"{kind} page {page.number + 1} has no stamp"


def test_no_official_names_on_any_document():
    rng, fake = random.Random(4), make_faker(4)
    for kind, document in every_builder(rng, fake).items():
        text = " ".join(page.get_text() for page in document).lower()
        for name in FORBIDDEN:
            assert name not in text, f"{kind} mentions {name!r}"


def test_unstamped_pages_cannot_be_saved(tmp_path):
    document = pymupdf.open()
    document.new_page()  # created without stamp.new_page()
    with pytest.raises(RuntimeError, match="no stamp"):
        save_pdf(document, tmp_path / "x.pdf")
    assert not (tmp_path / "x.pdf").exists()


def test_small_dataset_build(tmp_path):
    counts = Counts(
        positives=6,
        wrong_year=2,
        page1_only=1,
        missing_middle_page=1,
        t4=1,
        t1=1,
        gst_credit=1,
        gst_noa_trap=1,
        ccb=1,
        agency_letter=1,
        blank=1,
        letter=1,
        invoice=1,
        non_document_photo=1,
    )
    manifest_path = build_dataset(tmp_path / "ds", seed=5, counts=counts, log=lambda m: None)

    items = load_manifest(manifest_path)  # validates every row
    assert len(items) == 20
    for item in items:
        for file_name in item.files:
            assert (manifest_path.parent / file_name).exists()
        # Accepted years always come from the year rule: slot A {2024} or slot B {2025[, 2023]}.
        assert set(item.accepted_years) <= {2023, 2024, 2025}

    # Same seed, same manifest.
    again = build_dataset(tmp_path / "ds2", seed=5, counts=counts, log=lambda m: None)
    first = [json.loads(line)["id"] for line in manifest_path.read_text().splitlines()]
    second = [json.loads(line)["id"] for line in again.read_text().splitlines()]
    assert first == second
