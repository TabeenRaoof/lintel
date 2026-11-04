"""
The print pack: what gets printed must be stamped and sortable, and the manifest built from
Tabeen's photos must carry exactly the true answer for what was printed.
"""

import json
import shutil
from datetime import date

import pymupdf
import pytest
from PIL import ExifTags, Image

from lintel.generator.print_pack import build_pack, check_clean, photo_manifest
from lintel.generator.stamp import page_is_stamped


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    folder = tmp_path_factory.mktemp("print")
    pack = build_pack(folder, date(2026, 11, 12))
    return folder, pack


@pytest.fixture
def pack_dir(built, tmp_path):
    """A fresh copy of the built pack for each test, so photos added by one don't leak."""
    folder, _ = built
    copy = tmp_path / "print"
    shutil.copytree(folder, copy)
    return copy


def photos(folder, count, suffix=".jpg", exif=None):
    folder.mkdir(parents=True, exist_ok=True)
    for number in range(count):
        path = folder / f"IMG_{1000 + number}{suffix}"
        if suffix.lower() == ".heic":
            path.write_bytes(b"")  # Pillow can't write HEIC; only the name matters here
            continue
        Image.new("RGB", (60, 80), "white").save(path, exif=exif or Image.Exif())


def test_every_page_is_stamped_and_labelled(built):
    folder, pack = built
    with pymupdf.open(folder / "print-pack.pdf") as document:
        assert document.page_count == sum(d.pages for d in pack)
        assert 30 <= document.page_count <= 40  # what Tabeen offered to photograph
        start = 0
        for item in pack:
            for page in document.pages(start, start + item.pages):
                assert page_is_stamped(page)
                assert f"Print pack {item.id}" in page.get_text()
            start += item.pages
    assert sorted(p.name for p in (folder / "photos").iterdir()) == [d.id for d in pack]


def test_every_clean_pdf_gets_its_expected_result(built):
    folder, pack = built
    table = check_clean(folder, pack)
    assert not [line for line in table if "DIFFERENT" in line]
    assert len(table) == 2 + len(pack)


def test_true_answers_are_kept_with_the_application_date(built):
    folder, _ = built
    record = json.loads((folder / "pack.json").read_text())
    assert record["application_date"] == "2026-11-12"
    by_id = {d["id"]: d for d in record["documents"]}
    assert by_id["P01"]["true_class"] == "noa" and by_id["P01"]["accepted_years"] == [2024]
    assert by_id["P13"]["true_complete"] is False and by_id["P13"]["pages"] == 1
    assert by_id["P15"]["true_class"] == "other"  # the housing-office letter


def test_manifest_follows_the_photo_folders(pack_dir):
    photos(pack_dir / "photos" / "P01", 2)
    photos(pack_dir / "photos" / "P01-dark", 2)
    photos(pack_dir / "photos" / "P14-unreadable", 1)

    rows, missing = photo_manifest(pack_dir)
    by_id = {row["id"]: row for row in rows}

    assert set(by_id) == {
        "print-positive-P01",
        "print-positive-P01_dark",
        "print-t4-P14_unreadable",
    }
    assert by_id["print-positive-P01"]["files"] == [
        "photos/P01/IMG_1000.jpg",
        "photos/P01/IMG_1001.jpg",
    ]
    assert by_id["print-positive-P01"]["input_type"] == "photo"
    assert "printed_photo" in by_id["print-positive-P01"]["tags"]
    assert by_id["print-positive-P01_dark"]["true_readable"] is True
    assert by_id["print-t4-P14_unreadable"]["true_readable"] is False
    assert "P01" not in missing and "P02" in missing


@pytest.mark.parametrize(
    "folder, count, suffix, problem",
    [
        ("P01", 3, ".jpg", "3 photos for 2 printed pages"),
        ("P01", 2, ".HEIC", "HEIC"),
        ("Q01", 2, ".jpg", "name the folder after a document"),
    ],
)
def test_manifest_refuses_what_would_make_the_answer_wrong(
    pack_dir, folder, count, suffix, problem
):
    photos(pack_dir / "photos" / folder, count, suffix)
    with pytest.raises(ValueError, match=problem):
        photo_manifest(pack_dir)


def test_manifest_refuses_photos_with_a_location(pack_dir):
    exif = Image.Exif()
    exif[ExifTags.IFD.GPSInfo] = {ExifTags.GPS.GPSLatitudeRef: "N"}
    photos(pack_dir / "photos" / "P01", 2, exif=exif)
    with pytest.raises(ValueError, match="location data"):
        photo_manifest(pack_dir)


# --- Batch 2: the honest test (decision 57) ---


@pytest.fixture(scope="module")
def built_2(tmp_path_factory):
    folder = tmp_path_factory.mktemp("print-2")
    return folder, build_pack(folder, date(2026, 11, 12), batch=2)


def test_batch_2_has_20_documents_15_of_them_notices_all_stamped_and_labelled(built, built_2):
    folder, pack = built_2
    assert len(pack) == 20
    # 15 notices that should pass, like batch 1's 11; the wrong-year and page-1-only NOAs are
    # among the 5 that should get a warning.
    assert sum(d.kind in ("noa", "reassessment") for d in pack) == 15
    assert {d.kind for d in pack} >= {"wrong_year", "page1_only", "t4", "agency_letter"}
    with pymupdf.open(folder / "print-pack.pdf") as document:
        assert document.page_count == sum(d.pages for d in pack) == 45
        start = 0
        for item in pack:
            for page in document.pages(start, start + item.pages):
                assert page_is_stamped(page)
                assert f"Print pack 2, {item.id}" in page.get_text()  # never mixed with batch 1
            start += item.pages
    record = json.loads((folder / "pack.json").read_text())
    assert (
        record["batch"] == 2
        and record["seed"] != json.loads((built[0] / "pack.json").read_text())["seed"]
    )


def test_batch_2_clean_pdfs_get_their_expected_results(built_2):
    folder, pack = built_2
    assert not [line for line in check_clean(folder, pack) if "DIFFERENT" in line]


def test_batch_2_ids_never_collide_with_batch_1(built_2, tmp_path):
    copy = tmp_path / "print-2"
    shutil.copytree(built_2[0], copy)
    photos(copy / "photos" / "P01", built_2[1][0].pages)
    [row], _ = photo_manifest(copy)
    assert row["id"] == "print2-positive-P01" and "print_batch:2" in row["tags"]
