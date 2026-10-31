"""
The manifest: the list of test items and the true answer for each.

A manifest is a JSONL file (one JSON object per line). Each line describes one uploaded document:
which files make it up, how it was produced, and what the correct answer is. The data generator
writes the synthetic manifests; Tabeen writes the real held-out manifest by hand, outside the repo.

Example line:
    {"id": "pos-0007", "files": ["pos-0007.pdf"], "dataset": "synthetic_positive",
     "input_type": "text_pdf", "true_class": "noa", "true_year": 2024, "true_complete": true,
     "true_readable": true, "accepted_years": [2024], "tags": ["confuser:street_number"]}
"""

import json
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel

from lintel.verification.contract import NOA_CLASSES, DocumentClass


class Dataset(StrEnum):
    """Which test set an item belongs to. Results are always reported per set."""

    SYNTHETIC_POSITIVE = "synthetic_positive"  # generated NOAs and reassessments
    HARD_NEGATIVE = "hard_negative"  # other CRA documents, wrong years, missing pages
    EASY_NEGATIVE = "easy_negative"  # unrelated documents and photos
    REAL = "real"  # Tabeen's own documents: local only, never pooled with synthetic


class InputType(StrEnum):
    """How the document reached us. Text PDFs flatter every checker, so this is reported apart."""

    TEXT_PDF = "text_pdf"  # a PDF with a text layer, e.g. downloaded from CRA My Account
    SCANNED_PDF = "scanned_pdf"  # a PDF made of page images, no text layer
    PHOTO = "photo"  # phone photos, one image per page


class ManifestItem(BaseModel):
    id: str
    files: list[str]  # paths relative to the manifest's folder, in page order
    dataset: Dataset
    input_type: InputType

    # --- The true answer ---
    true_class: DocumentClass
    true_year: int | None = None  # None for documents with no tax year (a blank page, a photo)
    true_complete: bool = True  # False if pages were removed on purpose
    true_readable: bool = True  # False if the image was degraded beyond reading on purpose
    accepted_years: list[int]  # the years the slot accepts, e.g. [2024] or [2025, 2023]

    # Free-form labels for slicing results, e.g. "confuser:date_issued" or "page1_only".
    tags: list[str] = []


def should_pass(item: ManifestItem) -> bool:
    """
    The ground truth for "should the applicant see NO warning?".

    True only for an NOA or reassessment, for a year the slot accepts, with all needed pages,
    readable. Everything else should get a warning; if it doesn't, that's a miss.
    """
    return (
        item.true_class in NOA_CLASSES
        and item.true_year in item.accepted_years
        and item.true_complete
        and item.true_readable
    )


def load_manifest(manifest_path: Path) -> list[ManifestItem]:
    """Read a manifest file. Fails with the line number if a line is malformed."""
    items: list[ManifestItem] = []
    seen_ids: set[str] = set()

    with open(manifest_path, encoding="utf-8") as manifest_file:
        for line_number, line in enumerate(manifest_file, start=1):
            line = line.strip()
            if not line:
                continue  # allow blank lines

            try:
                item = ManifestItem(**json.loads(line))
            except Exception as exc:
                raise ValueError(f"{manifest_path}, line {line_number}: {exc}") from exc

            # Item ids are how a restarted run knows what's already done, so they must be unique.
            if item.id in seen_ids:
                raise ValueError(f"{manifest_path}, line {line_number}: duplicate id {item.id!r}")
            seen_ids.add(item.id)

            items.append(item)

    return items


def resolve_files(item: ManifestItem, manifest_path: Path) -> list[Path]:
    """Turn the item's relative file names into full paths next to the manifest."""
    base_folder = manifest_path.parent
    return [base_folder / file_name for file_name in item.files]


PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png"}


def photo_manifest(folder: Path) -> list[dict]:
    """
    Manifest lines for a folder of everyday photos (T6): each photo is one upload that is not an
    NOA and should get a warning. The items are tagged "everyday_photo" and get their own
    manifest, so they're reported apart from the synthetic non-document images.
    """
    lines = []
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() not in PHOTO_SUFFIXES:
            continue
        stem = path.stem.replace("-", "_")  # ids end in "-<name>"; the report groups on the dash
        lines.append(
            ManifestItem(
                id=f"everyday-{stem}",
                files=[path.name],
                dataset=Dataset.EASY_NEGATIVE,
                input_type=InputType.PHOTO,
                true_class=DocumentClass.OTHER,
                accepted_years=[2024],  # any year: a non-NOA should be warned either way
                tags=["everyday_photo"],
            ).model_dump(mode="json")
        )
    return lines
