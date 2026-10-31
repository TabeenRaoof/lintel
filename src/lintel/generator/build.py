"""
Build a complete synthetic test set: documents, scans, photos and the manifest.

Each item is one upload. It gets:
  - a slot context: an invented application date in 2026 and slot A or B, from which the year
    rule (year_rule.py) gives the accepted years, exactly as the app would,
  - one input type (text PDF, scanned PDF or photos), so ~600 items mean ~600 model calls,
  - its true answer in the manifest.

The manifest is shuffled (with the seed), so `--limit 20` gives a mix of everything.
Same seed, same dataset.
"""

import json
import random
import tempfile
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from lintel.generator import negatives
from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.noa import NoaSpec, build_noa
from lintel.generator.render import (
    make_non_document_photo,
    make_scanned_pdf,
    render_pages,
    save_photos,
)
from lintel.generator.stamp import save_pdf
from lintel.verification.year_rule import required_slots

APPLICATION_YEAR = 2026


@dataclass
class Counts:
    """How many items of each kind. The defaults give ~600 items (the Spark budget)."""

    positives: int = 300
    reassessment_share: float = 0.25
    wrong_year: int = 30
    page1_only: int = 15
    missing_middle_page: int = 10
    t4: int = 10
    t1: int = 10
    gst_credit: int = 5
    gst_noa_trap: int = 5
    ccb: int = 5
    agency_letter: int = 10
    blank: int = 30
    letter: int = 60
    invoice: int = 60
    non_document_photo: int = 50
    unreadable_photo_share: float = 0.12


@dataclass
class Recipe:
    kind: str
    dataset: str
    tags: list[str] = field(default_factory=list)


def _slot_context(rng: random.Random) -> tuple[str, list[int]]:
    """An invented application date in 2026 and a slot; returns (date, accepted years)."""
    application_date = date(APPLICATION_YEAR, 1, 1) + timedelta(days=rng.randint(0, 303))
    slot = rng.choice(required_slots(application_date))
    return application_date.isoformat(), sorted(slot.accepted_years)


def _recipes(counts: Counts) -> list[Recipe]:
    plan = [Recipe("positive", "synthetic_positive") for _ in range(counts.positives)]
    hard = {
        "wrong_year": counts.wrong_year,
        "page1_only": counts.page1_only,
        "missing_middle_page": counts.missing_middle_page,
        "t4": counts.t4,
        "t1": counts.t1,
        "gst_credit": counts.gst_credit,
        "gst_noa_trap": counts.gst_noa_trap,
        "ccb": counts.ccb,
        "agency_letter": counts.agency_letter,
    }
    easy = {
        "blank": counts.blank,
        "letter": counts.letter,
        "invoice": counts.invoice,
        "non_document_photo": counts.non_document_photo,
    }
    for kind, n in hard.items():
        plan += [Recipe(kind, "hard_negative", [kind]) for _ in range(n)]
    for kind, n in easy.items():
        plan += [Recipe(kind, "easy_negative", [kind]) for _ in range(n)]
    return plan


def build_dataset(out_dir: Path, seed: int = 2026, counts: Counts | None = None, log=print) -> Path:
    counts = counts or Counts()
    rng = random.Random(seed)
    fake = make_faker(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    files_dir = out_dir / "files"
    recipes = _recipes(counts)
    rng.shuffle(recipes)

    rows = []
    with tempfile.TemporaryDirectory() as scratch:
        scratch_dir = Path(scratch)
        for number, recipe in enumerate(recipes, start=1):
            item_id = f"{recipe.kind.replace('_', '-')}-{number:04d}"
            row = _build_item(item_id, recipe, rng, fake, counts, files_dir, scratch_dir)
            rows.append(row)
            if number % 50 == 0:
                log(f"{number}/{len(recipes)} items")

    manifest_path = out_dir / "manifest.jsonl"
    with open(manifest_path, "w", encoding="utf-8") as manifest:
        for row in rows:
            manifest.write(json.dumps(row) + "\n")
    log(f"Wrote {len(rows)} items to {manifest_path}")
    return manifest_path


def _build_item(item_id, recipe, rng, fake, counts, files_dir, scratch_dir) -> dict:
    application_date, accepted = _slot_context(rng)
    tags = list(recipe.tags)
    true_class, true_year, true_complete = "other", None, True

    # --- 1. Draw the document as a (stamped) text PDF ---
    document = None
    if recipe.kind in ("positive", "wrong_year", "page1_only", "missing_middle_page"):
        if recipe.kind == "wrong_year":
            true_year = rng.choice([y for y in range(2019, APPLICATION_YEAR) if y not in accepted])
        else:
            true_year = rng.choice(accepted)
        reassessment = rng.random() < counts.reassessment_share
        page_count = rng.choices([2, 3, 4], weights=[40, 35, 25])[0]
        drop: list[int] = []
        if recipe.kind == "page1_only":
            drop = list(range(2, page_count + 1))
            true_complete = False
        elif recipe.kind == "missing_middle_page":
            page_count = max(page_count, 3)
            drop = [2]  # the summary page with line 23600
            true_complete = False
        spec = NoaSpec(
            tax_year=true_year,
            person=make_person(fake, rng, year_like_street_number=rng.random() < 0.3),
            reassessment=reassessment,
            page_count=page_count,
            drop_pages=drop,
        )
        document = build_noa(spec, rng)
        tags += spec.tags
        true_class = "reassessment" if reassessment else "noa"
    elif recipe.kind == "non_document_photo":
        name = f"{item_id}.jpg"
        make_non_document_photo(files_dir / name, rng)
        return _row(
            item_id,
            [name],
            recipe,
            "photo",
            "other",
            None,
            True,
            True,
            accepted,
            application_date,
            tags,
        )
    else:
        person = make_person(fake, rng)
        year = rng.randint(2021, 2025)
        builders = {
            "t4": lambda: negatives.build_t4(rng, person, year, fake),
            "t1": lambda: negatives.build_t1_page(rng, person, year),
            "gst_credit": lambda: negatives.build_gst_credit_notice(rng, person, year),
            "gst_noa_trap": lambda: negatives.build_gst_noa_trap(rng, person),
            "ccb": lambda: negatives.build_ccb_notice(rng, person, year),
            "agency_letter": lambda: negatives.build_agency_letter(
                rng, person, APPLICATION_YEAR, fake
            ),
            "blank": lambda: negatives.build_blank(rng),
            "letter": lambda: negatives.build_letter(rng, fake),
            "invoice": lambda: negatives.build_invoice(rng, fake),
        }
        document = builders[recipe.kind]()
        true_class = "other" if recipe.dataset == "easy_negative" else "other_cra"
        if recipe.kind == "agency_letter":
            true_class = "other"

    text_pdf = scratch_dir / f"{item_id}.pdf"
    save_pdf(document, text_pdf)  # refuses to save an unstamped page

    # --- 2. Pick the input type and produce the files ---
    # A blank page has no text layer in real life: it's always a scan or a photo.
    choices = (
        ["scanned_pdf", "photo"] if recipe.kind == "blank" else ["text_pdf", "scanned_pdf", "photo"]
    )
    input_type = rng.choice(choices)
    true_readable = True

    if input_type == "text_pdf":
        names = [f"{item_id}.pdf"]
        (files_dir).mkdir(parents=True, exist_ok=True)
        (files_dir / names[0]).write_bytes(text_pdf.read_bytes())
    elif input_type == "scanned_pdf":
        names = [f"{item_id}.pdf"]
        make_scanned_pdf(render_pages(text_pdf), files_dir / names[0], rng)
    else:
        unreadable = rng.random() < counts.unreadable_photo_share
        names, photo_tags = save_photos(
            render_pages(text_pdf), files_dir, item_id, rng, unreadable=unreadable
        )
        tags += photo_tags
        true_readable = not unreadable

    return _row(
        item_id,
        names,
        recipe,
        input_type,
        true_class,
        true_year,
        true_complete,
        true_readable,
        accepted,
        application_date,
        tags,
    )


def _row(
    item_id,
    names,
    recipe,
    input_type,
    true_class,
    true_year,
    true_complete,
    true_readable,
    accepted,
    application_date,
    tags,
) -> dict:
    return {
        "id": item_id,
        "files": [f"files/{name}" for name in names],
        "dataset": recipe.dataset,
        "input_type": input_type,
        "true_class": true_class,
        "true_year": true_year,
        "true_complete": true_complete,
        "true_readable": true_readable,
        "accepted_years": accepted,
        "tags": sorted(set(tags)) + [f"application_date:{application_date}"],
    }
