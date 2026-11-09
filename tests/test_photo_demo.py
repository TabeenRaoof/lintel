"""
The photo demo pack is built from a print pack's photos, cleaned like uploads, and its README says
how the rules sorted the batch and checked each document. A tiny print pack is made here from
generated pages; the real photos stay in data/.
"""

import json
import random
import shutil
from datetime import date

import pytest
from PIL import ExifTags, Image

from lintel.generator import negatives
from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.noa import NoaSpec, build_noa
from lintel.generator.photo_demo import build
from lintel.generator.render import render_pages
from lintel.generator.stamp import save_pdf

pytestmark = pytest.mark.skipif(shutil.which("tesseract") is None, reason="needs Tesseract")


def write_print_pack(folder):
    """P01, a two-page 2024 NOA, and P14, a T4, as 'photos' with a location in them."""
    rng, fake = random.Random(3), make_faker(3)
    person = make_person(fake, rng)
    documents = [
        ("P01", "noa", "2024 NOA, 2 pages", "noa", 2024, "synthetic_positive",
         build_noa(NoaSpec(tax_year=2024, person=person, page_count=2), rng)),
        ("P14", "t4", "T4 slip for 2024", "other_cra", None, "hard_negative",
         negatives.build_t4(rng, person, 2024, fake)),
    ]  # fmt: skip
    pack, manifest = [], []
    for doc_id, kind, what, true_class, year, dataset, document in documents:
        save_pdf(document, folder / f"{doc_id}.pdf")
        files = []
        for n, page in enumerate(render_pages(folder / f"{doc_id}.pdf"), start=1):
            exif = Image.Exif()
            exif[ExifTags.IFD.GPSInfo] = {ExifTags.GPS.GPSLatitudeRef: "N"}
            path = folder / "photos" / doc_id / f"IMG_{n}.JPG"
            path.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(page).save(path, format="JPEG", exif=exif.tobytes())
            files.append(str(path.relative_to(folder)))
        pack.append({"id": doc_id, "what": what, "kind": kind, "true_year": year})
        manifest.append(
            {
                "id": f"print-{kind}-{doc_id}",
                "files": files,
                "dataset": dataset,
                "input_type": "photo",
                "true_class": true_class,
                "true_year": year,
                "accepted_years": [2024],
                "tags": ["printed_photo"],
            }
        )
    (folder / "pack.json").write_text(json.dumps({"documents": pack}))
    (folder / "manifest.jsonl").write_text("".join(json.dumps(m) + "\n" for m in manifest))


def test_the_photo_demo_pack_is_cleaned_and_its_readme_compares_the_checkers(tmp_path):
    print_dir, out = tmp_path / "print", tmp_path / "out"
    print_dir.mkdir()
    write_print_pack(print_dir)

    lines = build(
        print_dir,
        out,
        date(2026, 11, 12),
        ["P01", "P14", "G01", "D01", "G02"],
        model=None,
        duplicate_of=("P01", 2),
    )

    batch = sorted(path.name for path in (out / "batch").iterdir())
    assert batch == [
        "D01-photo.jpg",
        "G01-invoice.pdf",
        "G02-proof-of-income-2025.pdf",
        "P01-noa-2024-p1.jpg",
        "P01-noa-2024-p2.jpg",
        "P14-t4-slip-p1.jpg",
    ]
    for path in (out / "all").glob("*.jpg"):
        with Image.open(path) as image:
            assert len(image.getexif()) == 0  # copied like an upload: no location

    readme = (out / "README.md").read_text()
    assert readme == "\n".join(lines)
    # The rules sort the clean pages right: the NOA to slot A, the T4 not needed.
    photos = "P01-noa-2024-p1.jpg, P01-noa-2024-p2.jpg"
    assert f"| P01 | 2024 NOA, 2 pages | {photos} | A | A ✓ |" in lines
    assert "| P14 | T4 slip for 2024 | P14-t4-slip-p1.jpg | not needed | not needed ✓ |" in lines
    # The invoice chosen by mistake is flagged and left out of both slots.
    invoice = "Invoice, chosen by mistake (generated PDF)"
    assert f"| G01 | {invoice} | G01-invoice.pdf | not needed | not needed ✓ |" in lines
    # The photo chosen twice, first in the file picker: flagged, and P01 stays whole.
    again = "P01's page 2 again, chosen twice"
    assert f"| D01 | {again} | D01-photo.jpg | duplicate | duplicate ✓ |" in lines
    # The Proof of Income Statement goes to the optional slot P (decision 78).
    statement = "Proof of Income Statement for 2025 (generated PDF)"
    assert f"| G02 | {statement} | G02-proof-of-income-2025.pdf | P | P ✓ |" in lines
    # And check each one right on its own.
    assert "| P01 | 2024 NOA, 2 pages | no warning | no warning ✓ |" in lines
    assert "| P14 | T4 slip for 2024 | a warning | not_noa ✓ |" in lines
    assert f"| G01 | {invoice} | a warning | not_noa ✓ |" in lines
    assert not any(line.startswith("| D01 | ") and "warning" in line for line in lines)
    assert not any(line.startswith("| G02 | ") and "warning" in line for line in lines)
    assert "- Rules: wrongly warned 0 of 1 NOAs; let 0 of 2 wrong documents through" in readme


def test_a_document_not_in_the_print_pack_is_refused(tmp_path):
    print_dir = tmp_path / "print"
    print_dir.mkdir()
    write_print_pack(print_dir)
    with pytest.raises(ValueError, match="Not in the print pack: P99"):
        build(print_dir, tmp_path / "out", date(2026, 11, 12), ["P01", "P99"], model=None)
