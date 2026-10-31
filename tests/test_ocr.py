"""
Tests for the OCR backend on generated scans and photos. Skipped if Tesseract isn't installed.
"""

import random
import shutil

import cv2
import pytest

from lintel.generator import negatives
from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.noa import NoaSpec, build_noa
from lintel.generator.render import make_scanned_pdf, photograph, render_pages, save_photos
from lintel.generator.stamp import save_pdf
from lintel.verification.contract import DocumentClass, Issue, Source
from lintel.verification.decide import verify_document
from lintel.verification.ocr import OcrVerifier
from lintel.verification.pipeline import RulesVerifier

pytestmark = pytest.mark.skipif(shutil.which("tesseract") is None, reason="needs Tesseract")


@pytest.fixture
def noa_pdf(tmp_path):
    rng, fake = random.Random(11), make_faker(11)
    path = tmp_path / "noa.pdf"
    spec = NoaSpec(tax_year=2024, person=make_person(fake, rng), page_count=2)
    save_pdf(build_noa(spec, rng), path)
    return path


def test_scanned_pdf(noa_pdf, tmp_path):
    scanned = tmp_path / "scan.pdf"
    make_scanned_pdf(render_pages(noa_pdf), scanned, random.Random(1))
    result = verify_document(OcrVerifier(), [scanned], {2024})
    assert result.document_class == DocumentClass.NOA
    assert result.tax_year == 2024
    assert result.issues == []


def test_phone_photos_one_file_per_page(noa_pdf, tmp_path):
    names, _ = save_photos(render_pages(noa_pdf), tmp_path, "noa", random.Random(2))
    result = verify_document(OcrVerifier(), [tmp_path / n for n in names], {2024})
    assert result.document_class == DocumentClass.NOA
    assert result.tax_year == 2024
    assert result.complete is True
    assert result.readable is True
    assert len(result.page_blur_scores) == 2


def test_sideways_photo_is_turned_upright(noa_pdf, tmp_path):
    pages = render_pages(noa_pdf)
    paths = []
    for number, page in enumerate(pages, start=1):
        photo, _ = photograph(page, random.Random(number))
        photo = cv2.rotate(photo, cv2.ROTATE_90_CLOCKWISE)
        path = tmp_path / f"p{number}.jpg"
        cv2.imwrite(str(path), cv2.cvtColor(photo, cv2.COLOR_RGB2BGR))
        paths.append(path)
    result = verify_document(OcrVerifier(), paths, {2024})
    assert result.document_class == DocumentClass.NOA
    assert result.tax_year == 2024


def test_blank_page_is_not_an_noa_rather_than_unreadable(tmp_path):
    blank = tmp_path / "blank.pdf"
    save_pdf(negatives.build_blank(random.Random(3)), blank)
    names, _ = save_photos(render_pages(blank), tmp_path, "blank", random.Random(3))
    result = verify_document(OcrVerifier(), [tmp_path / names[0]], {2024})
    assert result.issues == [Issue.NOT_NOA]


def test_very_blurry_photo_is_unreadable(noa_pdf, tmp_path):
    names, _ = save_photos(render_pages(noa_pdf)[:1], tmp_path, "blurry", random.Random(4))
    path = tmp_path / names[0]
    image = cv2.imread(str(path))
    cv2.imwrite(str(path), cv2.GaussianBlur(image, (0, 0), 7))
    result = verify_document(OcrVerifier(), [path], {2024})
    assert Issue.UNREADABLE in result.issues


def test_rules_pipeline_uses_the_text_layer_when_there_is_one(noa_pdf, tmp_path):
    assert RulesVerifier().check([noa_pdf]).source == Source.TEXT_LAYER
    scanned = tmp_path / "scan.pdf"
    make_scanned_pdf(render_pages(noa_pdf), scanned, random.Random(5))
    assert RulesVerifier().check([scanned]).source == Source.OCR_RULES
