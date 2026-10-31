"""
The demo pack must behave on stage exactly as its README says.
"""

import random
import shutil
from datetime import date

import cv2
import numpy as np
import pymupdf
import pytest

from lintel.generator.demo import build_demo, check_pack
from lintel.generator.render import photograph
from lintel.generator.stamp import page_is_stamped

pytestmark = pytest.mark.skipif(shutil.which("tesseract") is None, reason="needs Tesseract")


def test_every_demo_file_gets_its_expected_result(tmp_path):
    application_date = date(2026, 11, 12)
    pack = build_demo(tmp_path, application_date)
    table = check_pack(tmp_path, pack, application_date)

    assert len(pack) == 8
    assert not [line for line in table if "DIFFERENT" in line]
    assert (tmp_path / "01-noa-2024-downloaded.pdf").exists()  # years follow the date
    assert (tmp_path / "02-noa-2025-photos-p2.jpg").exists()


def test_demo_pdfs_are_stamped(tmp_path):
    build_demo(tmp_path, date(2026, 11, 12))
    for pdf in tmp_path.glob("*.pdf"):
        if "scanned" in pdf.name:
            continue  # a scan is an image of stamped pages; there's no text to check
        with pymupdf.open(pdf) as document:
            assert all(page_is_stamped(page) for page in document), pdf.name


def test_forcing_a_turn_keeps_the_random_sequence():
    """Seeded datasets must not change because the demo can fix a photo's orientation."""
    page = np.full((200, 150, 3), 255, np.uint8)
    cv2.putText(page, "Tax year 2024", (5, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)

    free, forced = random.Random(5), random.Random(5)
    photograph(page, free)
    _, tags = photograph(page, forced, turn="rotated_90")

    assert "rotated_90" in tags
    assert free.random() == forced.random()  # both generators are at the same point
