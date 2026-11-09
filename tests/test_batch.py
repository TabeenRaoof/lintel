"""
Batch upload (decision 62): page labels, grouping in plain code, slot proposals, the confirm step,
what a batch keeps afterwards; iPhone photos (HEIC, decision 63) and photo metadata.
"""

import io
import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import ExifTags, Image, ImageOps, PngImagePlugin
from sqlalchemy import select

from lintel.app import models
from lintel.app.batch import (
    SlotOption,
    batch_folder,
    describe,
    find_repeats,
    page_fingerprints,
    propose_slot,
    purge_expired_batches,
    sort_files,
)
from lintel.app.config import Settings
from lintel.app.db import Base, make_engine, make_session_factory
from lintel.app.main import create_app
from lintel.app.seed import seed
from lintel.app.storage import UploadRejected, detect_type, store_files
from lintel.generator import negatives
from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.noa import NoaSpec, build_noa
from lintel.verification.contract import CheckResult, DocumentClass, Source
from lintel.verification.grouping import GroupedDocument, group_pages
from lintel.verification.pages import (
    BLANK_PAGE,
    MODEL_NOT_NOA,
    PAGE_SCHEMA,
    BatchFile,
    PageReading,
    PageRole,
    PageType,
    RulesPageClassifier,
    VisionPageClassifier,
    make_page_classifier,
    merge_page,
)
from lintel.verification.pipeline import RulesVerifier

PASSWORD = "correct-horse-battery"
PHOTO = BatchFile(Path("photo.jpg"), is_pdf=False)
PDF = BatchFile(Path("file.pdf"), is_pdf=True)


def page(file_index, doc_type="noa", role="other_page", year=None, **extra) -> PageReading:
    return PageReading(
        doc_type=PageType(doc_type),
        page_role=PageRole(role),
        shows_line_23600=extra.pop("line", False),
        tax_year=year,
        readable=extra.pop("readable", True),
        file_index=file_index,
        page_in_file=extra.pop("page_in_file", 1),
        **extra,
    )


def sizes(documents) -> list[int]:
    return [len(document.pages) for document in documents]


# ---------------------------------------------------------------------------
# Grouping (plain code)
# ---------------------------------------------------------------------------


def test_photos_of_one_notice_are_one_document_in_any_order():
    pages = [
        page(0, year=2024),  # page 2 photographed first
        page(1, role="first_page", year=2024),
        page(2),  # page 3, year not read
    ]
    [document] = group_pages(pages, [PHOTO] * 3)
    assert document.doc_type == PageType.NOA and document.tax_year == 2024


def test_photos_of_two_years_split_on_the_year_or_a_second_page_one():
    pages = [
        page(0, role="first_page", year=2024),
        page(1, year=2024),
        page(2, role="first_page"),  # 2025's page 1, year not read: split as a second page 1
        page(3, year=2025),
    ]
    documents = group_pages(pages, [PHOTO] * 4)
    assert sizes(documents) == [2, 2]
    assert [d.tax_year for d in documents] == [2024, 2025]


def test_a_pdf_never_joins_another_file():
    pages = [
        page(0, role="first_page", year=2024, page_in_file=1),
        page(0, year=2024, page_in_file=2),
        page(1, page_in_file=1),  # another PDF whose year wasn't read
    ]
    assert sizes(group_pages(pages, [PDF, PDF])) == [2, 1]


def test_a_pdf_holding_two_notices_is_split():
    pages = [
        page(0, role="first_page", year=2024, page_in_file=1),
        page(0, year=2024, page_in_file=2),
        page(0, role="first_page", year=2025, page_in_file=3),
        page(0, year=2025, page_in_file=4),
    ]
    assert sizes(group_pages(pages, [PDF])) == [2, 2]


def test_the_more_information_page_joins_by_its_page_number():
    pages = [
        page(0, role="first_page", year=2024, marker=1, page_in_file=1),
        page(0, year=2024, marker=2, page_in_file=2),
        page(0, "other", "not_noa", marker=3, page_in_file=3),  # "Page 3", no year
        page(0, "other", "not_noa", page_in_file=4),  # no "Page N": something else
    ]
    assert sizes(group_pages(pages, [PDF])) == [3, 1]


def test_a_repeated_page_number_starts_a_new_notice():
    pages = [
        page(0, role="first_page", year=2024, marker=1, page_in_file=1),
        page(0, year=2024, marker=2, page_in_file=2),
        page(0, year=2024, marker=2, page_in_file=3),
    ]
    assert sizes(group_pages(pages, [PDF])) == [2, 1]


def test_an_unreadable_photo_stands_alone_without_splitting_the_notice():
    pages = [
        page(0, role="first_page", year=2024),
        page(1, "other", "not_noa", readable=False),
        page(2, year=2024),
    ]
    documents = group_pages(pages, [PHOTO] * 3)
    assert sizes(documents) == [2, 1]
    assert documents[0].readable and not documents[1].readable


def test_other_documents_join_only_by_page_number_and_never_with_a_notice():
    pages = [
        page(0, "housing_letter", "not_noa", marker=1, page_in_file=1),
        page(0, "housing_letter", "not_noa", marker=2, page_in_file=2),  # "Page 2 of 2"
        page(1, role="first_page", year=2024),
    ]
    documents = group_pages(pages, [PDF, PHOTO])
    assert sizes(documents) == [2, 1]
    assert documents[0].doc_type == PageType.HOUSING_LETTER and documents[1].is_noa


def test_two_other_documents_of_the_same_kind_stay_apart():
    # Found in the browser: a T4 and a GST/HST notice, photographed one after the other, became
    # one "other CRA document". Same kind isn't enough; only "Page N" carrying on joins them.
    pages = [
        page(0, "other_cra", "not_noa", looks_like="T4 slip"),
        page(1, "other_cra", "not_noa", looks_like="GST/HST credit notice"),
        page(2, "other_cra", "not_noa", looks_like="T4 slip"),  # same kind and label, no "Page N"
        page(3, "pay_stub", "not_noa", marker=2),  # "Page 2", but a different kind
    ]
    assert sizes(group_pages(pages, [PHOTO] * 4)) == [1, 1, 1, 1]


def test_a_reassessment_page_makes_the_document_a_reassessment():
    pages = [
        page(0, "reassessment", "first_page", 2023, page_in_file=1),
        page(0, "noa", "other_page", 2023, page_in_file=2),  # page 3: just the "Tax year" box
    ]
    [document] = group_pages(pages, [PDF])
    assert document.doc_type == PageType.REASSESSMENT


def test_page_numbers_that_run_on_keep_a_notice_together_despite_a_misread_year():
    # Batch 1, P01 (Nov 8): the model read 2004 on page 1, probably the street number; the
    # rules read 2024 on page 2. "Page 1", "Page 2" keep it one notice; the rules' year wins.
    pages = [
        page(0, role="first_page", year=2004, marker=1),
        page(1, year=2024, marker=2, rules_year=2024),
    ]
    [document] = group_pages(pages, [PHOTO] * 2)
    assert document.tax_year == 2024 and document.years == {2004, 2024}


def test_two_years_with_equal_weight_leave_the_year_to_the_applicant():
    pages = [page(0, role="first_page", year=2004, marker=1), page(1, year=2024, marker=2)]
    [document] = group_pages(pages, [PHOTO] * 2)
    assert document.tax_year is None
    assert propose_slot(document, OPTIONS) == (None, "years_differ")


def test_without_page_numbers_a_different_year_still_starts_a_new_notice():
    pages = [page(0, role="first_page", year=2024), page(1, year=2025)]
    assert sizes(group_pages(pages, [PHOTO] * 2)) == [1, 1]


def test_the_more_information_page_joins_when_a_model_calls_it_a_tax_document():
    # gemma3:4b called the last page of P04 and P09 "another tax-agency document" (Nov 8).
    pages = [
        page(0, role="first_page", year=2024, marker=1),
        page(1, year=2024, marker=2),
        page(2, year=2024, marker=3),
        page(3, "other_cra", "not_noa", marker=4, looks_like=MODEL_NOT_NOA),
    ]
    assert sizes(group_pages(pages, [PHOTO] * 4)) == [4]
    # A page the rules recognised as a document of its own never joins, numbered or not.
    pages[3] = page(3, "other_cra", "not_noa", marker=4, looks_like="T4 slip")
    assert sizes(group_pages(pages, [PHOTO] * 4)) == [3, 1]


# ---------------------------------------------------------------------------
# Slot proposals (plain code)
# ---------------------------------------------------------------------------

OPTIONS = [SlotOption(1, "A", [2024, 2023]), SlotOption(2, "B", [2025, 2024])]


@pytest.mark.parametrize(
    "pages, expected",
    [
        ([page(0, role="first_page", year=2024)], (1, "matches")),  # A's preferred year
        ([page(0, "reassessment", "first_page", 2025)], (2, "matches")),
        ([page(0, role="first_page", year=2023)], (1, "matches")),  # early-year window
        ([page(0, role="first_page", year=2021)], (None, "wrong_year")),
        ([page(0, role="first_page")], (None, "year_not_found")),
        ([page(0, "other_cra", "not_noa", looks_like="T4 slip")], (None, "not_noa")),
        ([page(0, "other", "not_noa", readable=False)], (None, "unreadable")),
    ],
)
def test_proposed_slot(pages, expected):
    [document] = group_pages(pages, [PDF])
    assert propose_slot(document, OPTIONS) == expected


# ---------------------------------------------------------------------------
# The rules, page by page, on generated documents
# ---------------------------------------------------------------------------


def noa_document(year, pages=2, reassessment=False, seed=1) -> pymupdf.Document:
    rng = random.Random(seed)
    person = make_person(make_faker(seed), rng)
    spec = NoaSpec(tax_year=year, person=person, page_count=pages, reassessment=reassessment)
    return build_noa(spec, rng)


def pdf_bytes(*documents: pymupdf.Document) -> bytes:
    combined = pymupdf.open()
    for document in documents:
        combined.insert_pdf(document)
    return combined.tobytes()


def write(tmp_path, name, data) -> BatchFile:
    path = tmp_path / name
    path.write_bytes(data)
    return BatchFile(path, is_pdf=name.endswith(".pdf"))


def test_rules_label_every_page_of_a_four_page_notice(tmp_path):
    file = write(tmp_path, "noa.pdf", pdf_bytes(noa_document(2024, pages=4)))
    pages = RulesPageClassifier().classify([file])
    assert [(p.doc_type, p.page_role, p.tax_year) for p in pages] == [
        (PageType.NOA, PageRole.FIRST_PAGE, 2024),
        (PageType.NOA, PageRole.OTHER_PAGE, 2024),
        (PageType.NOA, PageRole.OTHER_PAGE, 2024),
        (PageType.OTHER, PageRole.NOT_NOA, None),  # "More information": no year, "Page 4"
    ]
    assert [p.shows_line_23600 for p in pages] == [False, True, False, False]
    assert pages[3].marker == 4
    [document] = group_pages(pages, [file])
    assert len(document.pages) == 4 and document.tax_year == 2024


def test_rules_never_call_a_lookalike_page_an_noa(tmp_path):
    rng, fake = random.Random(3), make_faker(3)
    person = make_person(fake, rng)
    lookalikes = {
        "t4": negatives.build_t4(rng, person, 2024, fake),
        "t1": negatives.build_t1_page(rng, person, 2024),
        "gst": negatives.build_gst_credit_notice(rng, person, 2024),
        "ccb": negatives.build_ccb_notice(rng, person, 2024),
        "gst-noa-trap": negatives.build_gst_noa_trap(rng, person),
        "housing-letter": negatives.build_agency_letter(rng, person, 2026, fake),
    }
    for name, document in lookalikes.items():
        file = write(tmp_path, f"{name}.pdf", pdf_bytes(document))
        for reading in RulesPageClassifier().classify([file]):
            assert reading.doc_type not in (PageType.NOA, PageType.REASSESSMENT), name
            assert reading.page_role == PageRole.NOT_NOA, name
    # "Dear ..." and "Sincerely": recognised as a letter, which the combined labels trust.
    [letter] = RulesPageClassifier().classify([BatchFile(tmp_path / "housing-letter.pdf", True)])
    assert letter.looks_like == "letter"


def test_rules_split_a_pdf_holding_two_notices(tmp_path):
    file = write(tmp_path, "both.pdf", pdf_bytes(noa_document(2024), noa_document(2025, seed=2)))
    documents = group_pages(RulesPageClassifier().classify([file]), [file])
    assert [(len(d.pages), d.tax_year) for d in documents] == [(2, 2024), (2, 2025)]


# ---------------------------------------------------------------------------
# A vision model, page by page (fake Ollama server)
# ---------------------------------------------------------------------------


def test_vision_classifier_asks_once_per_page_with_the_v2_schema(tmp_path):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        answer = {
            "doc_type": "housing_letter",
            "page_role": "not_noa",
            "shows_line_23600": False,
            "tax_year": None,
            "readable": True,
        }
        return httpx.Response(200, json={"message": {"content": json.dumps(answer)}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    file = write(tmp_path, "noa.pdf", pdf_bytes(noa_document(2024)))
    pages = VisionPageClassifier("some-model", client=client).classify([file])

    assert len(requests) == 2  # one per page
    assert requests[0]["format"] == PAGE_SCHEMA and requests[0]["think"] is False
    assert requests[0]["options"]["num_ctx"] == 4096  # set by the request on every machine
    assert len(requests[0]["messages"][0]["images"]) == 1
    assert [(p.page_in_file, p.doc_type) for p in pages] == [
        (1, PageType.HOUSING_LETTER),
        (2, PageType.HOUSING_LETTER),
    ]
    # The applicant's table doesn't repeat the model's guess of what it is (Nov 7).
    assert pages[0].looks_like == "not a Notice of Assessment"


def fake_model(answers):
    """A page classifier whose fake Ollama server gives these answers, one per page, in order."""
    replies = iter(answers)

    def handler(request: httpx.Request) -> httpx.Response:
        labels = {"shows_line_23600": False, "readable": True, **next(replies)}
        return httpx.Response(200, json={"message": {"content": json.dumps(labels)}})

    return VisionPageClassifier(
        "some-model", client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def test_the_model_reads_the_page_number_and_the_page_role_follows_it(tmp_path):
    # gemma3:4b called 17 of 20 later NOA pages "first_page" on batch 1 (Nov 8), so grouping
    # split the notices; the "Page N" it read was right on every page.
    model = fake_model(
        [
            {"doc_type": "noa", "page_role": "first_page", "page_number": 1, "tax_year": 2024},
            {"doc_type": "noa", "page_role": "first_page", "page_number": 2, "tax_year": 2024},
            {"doc_type": "noa", "page_role": "first_page", "page_number": None, "tax_year": 2024},
            {
                "doc_type": "other_cra",
                "page_role": "other_page",
                "page_number": 99,
                "tax_year": None,
            },
        ]
    )
    file = write(tmp_path, "noa.pdf", pdf_bytes(noa_document(2024, pages=4)))
    pages = model.classify([file])
    assert [(p.page_role, p.marker) for p in pages] == [
        (PageRole.FIRST_PAGE, 1),
        (PageRole.OTHER_PAGE, 2),
        (PageRole.FIRST_PAGE, None),  # no number: the model's own answer
        (PageRole.NOT_NOA, None),  # "Page 99" isn't a page number we believe
    ]
    assert "page_number" in PAGE_SCHEMA["required"]


def test_merging_the_rules_and_the_model_page_by_page():
    # P15: the model called the housing office's letter a 2025 NOA; the rules recognised a letter.
    letter = merge_page(
        page(0, "other", "not_noa", looks_like="letter"),
        page(0, role="first_page", year=2025, marker=1),
    )
    assert (letter.doc_type, letter.page_role, letter.looks_like) == (
        PageType.OTHER,
        PageRole.NOT_NOA,
        "letter",
    )
    # P02's page 3: the rules saw NOA signs and "Page 3"; the model, another tax document.
    third = merge_page(
        page(0, "noa", "other_page", 2025, marker=3, rules_year=2025),
        page(0, "other_cra", "not_noa", 2025, marker=3, looks_like=MODEL_NOT_NOA),
    )
    assert (third.doc_type, third.page_role, third.looks_like) == (
        PageType.NOA,
        PageRole.OTHER_PAGE,
        None,
    )
    # OCR read nothing: the model's answer, its page number deciding the role.
    unread = merge_page(
        page(0, "other", "not_noa", looks_like=BLANK_PAGE),
        page(0, "reassessment", "first_page", 2004, marker=2),
    )
    assert (unread.doc_type, unread.page_role, unread.tax_year, unread.rules_year) == (
        PageType.REASSESSMENT,
        PageRole.OTHER_PAGE,
        2004,
        None,
    )
    # Both read a year and a number: the rules' reading wins.
    both = merge_page(
        page(0, "noa", "other_page", 2024, marker=2, rules_year=2024),
        page(0, role="first_page", year=2004, marker=1),
    )
    assert (both.tax_year, both.marker, both.page_role, both.rules_year) == (
        2024,
        2,
        PageRole.OTHER_PAGE,
        2024,
    )
    # Readable if either could read it.
    blurry_to_ocr = page(0, "other", "not_noa", readable=False)
    assert merge_page(blurry_to_ocr, page(0, role="first_page", year=2024)).readable


def test_the_combined_classifier_runs_both_and_merges(tmp_path):
    rng, fake = random.Random(3), make_faker(3)
    letter = negatives.build_agency_letter(rng, make_person(fake, rng), 2026, fake)
    files = [
        write(tmp_path, "letter.pdf", pdf_bytes(letter)),
        write(tmp_path, "noa.pdf", pdf_bytes(noa_document(2024, pages=3))),
    ]
    # A model that calls every page page 1 of a 2025 NOA, like gemma3:4b on the letter.
    wrong = {"doc_type": "noa", "page_role": "first_page", "page_number": 1, "tax_year": 2025}
    classifier = make_page_classifier("rules+vlm:some-model")
    assert classifier.name == "rules+vlm:some-model"
    classifier.model = fake_model([wrong] * 4)
    documents = group_pages(classifier.classify(files), files)
    assert [(d.doc_type, len(d.pages), d.tax_year) for d in documents] == [
        (PageType.OTHER, 1, None),  # the letter, recognised by the rules
        (PageType.NOA, 3, 2024),  # the rules' "Page N" and years
    ]


def test_the_table_says_what_the_model_saw_only_as_far_as_it_matters():
    """An invoice the model called "another tax-agency document" is shown as not an NOA; the
    rules' own labels name the document. No tax year after anything but an NOA."""
    options = [SlotOption(1, "A", [2024])]
    model_row = {
        "doc_type": "other_cra",
        "tax_year": 2024,
        "looks_like": "not a Notice of Assessment",
        "reason": "not_noa",
    }
    label, note = describe(model_row, options)
    assert label == "Not a Notice of Assessment"
    assert note == 'Set to "Don\'t use". If this application asks for it, choose where it goes.'
    rules_row = {**model_row, "looks_like": "T4 slip"}
    assert describe(rules_row, options)[0] == "T4 slip"


# ---------------------------------------------------------------------------
# Duplicates: the same pages chosen twice
# ---------------------------------------------------------------------------


def test_a_file_repeats_another_when_all_its_pages_are_in_it():
    whole, t4, page_one = ["p1", "p2", "p3"], ["t4"], ["p1"]
    # Of two copies the first stays; page 1 alone repeats the whole notice.
    assert find_repeats([whole, t4, list(whole), page_one, list(t4)]) == {2: 0, 3: 0, 4: 1}
    assert find_repeats([page_one, whole]) == {0: 1}  # even when chosen first
    assert find_repeats([["p1"], ["p2"], ["p1", "p4"]]) == {0: 2}


def test_the_same_page_in_two_pdfs_matches_but_a_new_photo_of_it_does_not(tmp_path):
    whole = write(tmp_path, "noa.pdf", pdf_bytes(noa_document(2024, pages=3)))
    first = pymupdf.open()
    first.insert_pdf(noa_document(2024, pages=3), to_page=0)
    page_one = write(tmp_path, "page1.pdf", first.tobytes())
    assert find_repeats([page_fingerprints(page_one), page_fingerprints(whole)]) == {0: 1}

    pixmap = noa_document(2024)[0].get_pixmap(dpi=60)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    photos = []
    for quality in (80, 81):  # the same page, photographed (encoded) twice
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=quality)
        photos.append(write(tmp_path, f"photo{quality}.jpg", buffer.getvalue()))
    assert find_repeats([page_fingerprints(photo) for photo in photos]) == {}


def test_of_two_identical_photos_the_one_that_fits_its_notice_stays(tmp_path):
    # The copy has a name a file picker puts first ("IMG_4521.jpg"), away from its notice.
    files = [
        write(tmp_path, "IMG_4521.jpg", b"noa page-2 2024"),
        write(tmp_path, "t4.jpg", b"t4"),
        write(tmp_path, "p1.jpg", b"noa first 2024"),
        write(tmp_path, "p2.jpg", b"noa page-2 2024"),
        write(tmp_path, "p3.jpg", b"noa page-3 2024"),
    ]
    names = [file.path.name for file in files]
    _, rows = sort_files(files, names, FakePageClassifier(), OPTIONS)
    assert [(row["pages"], row["reason"]) for row in rows] == [
        ([1], "not_noa"),
        ([2, 3, 4], "matches"),  # p1, p2, p3: one notice
        ([0], "duplicate"),  # the copy, though chosen first
    ]
    assert rows[2]["duplicate_of"] == "p2.jpg"


# ---------------------------------------------------------------------------
# The API, with a fake page classifier and a fake checker
# ---------------------------------------------------------------------------


class FakePageClassifier:
    """One page per file, from its bytes: b'%PDF- first noa 2024', b'%PDF- t4', anything else
    is an "other" page."""

    name = "fake-pages"

    def classify(self, files):
        result = []
        for index, file in enumerate(files):
            text = file.path.read_bytes()[:80].decode("latin-1")
            words = text.split()
            if "t4" in words:
                labels = {"doc_type": "other_cra", "page_role": "not_noa", "tax_year": None}
                looks_like = "T4 slip"
            elif "noa" in words or "reassessment" in words:
                labels = {
                    "doc_type": "reassessment" if "reassessment" in words else "noa",
                    "page_role": "first_page" if "first" in words else "other_page",
                    "tax_year": int(words[-1]),
                }
                looks_like = None
            else:
                labels = {"doc_type": "other", "page_role": "not_noa", "tax_year": None}
                looks_like = None
            result.append(
                PageReading(
                    **labels,
                    shows_line_23600=False,
                    readable=True,
                    file_index=index,
                    page_in_file=1,
                    looks_like=looks_like,
                )
            )
        return result


class BrokenPageClassifier:
    name = "broken"

    def classify(self, files):
        raise httpx.ConnectError("model server down")


class FakeVerifier:
    """The single-document check, from the bytes: b'%PDF- first noa 2024' -> a complete 2024
    NOA; b'%PDF- t4' -> a T4."""

    name = "fake"

    def check(self, files):
        text = files[0].read_bytes().decode("latin-1")
        if "t4" in text:
            return CheckResult(
                backend=self.name,
                source=Source.TEXT_LAYER,
                document_class=DocumentClass.OTHER_CRA,
                looks_like="T4 slip",
            )
        kind = DocumentClass.REASSESSMENT if "reassessment" in text else DocumentClass.NOA
        return CheckResult(
            backend=self.name,
            source=Source.TEXT_LAYER,
            document_class=kind,
            tax_year=int(text.split()[-1]),
            complete=True,
            readable=True,
        )

    def describe(self):
        return {"backend": "fake"}


def make_env(tmp_path, verifier=None, classifier=None):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path}/test.db",
        storage_dir=tmp_path / "uploads",
        session_secret="test-secret",
    )
    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    seed(factory, PASSWORD)
    app = create_app(
        settings,
        fast_verifier=verifier or FakeVerifier(),
        create_tables=False,
        page_classifier=classifier or FakePageClassifier(),
    )
    with factory() as db:
        agency_id = db.scalars(select(models.Agency)).first().id
    return TestClient(app), factory, agency_id, settings


def new_application(client, agency_id, adults=1) -> str:
    members = [
        {"full_name": f"Adult {n}", "date_of_birth": "1980-03-04"} for n in range(adults)
    ] + [{"full_name": "Child", "date_of_birth": "2018-05-06"}]
    response = client.post(
        "/api/applications",
        json={"agency_id": agency_id, "contact_name": "Adult 0", "members": members},
    )
    return response.json()["token"]


def slot_years(client, token) -> dict[str, tuple[int, int]]:
    """{"A": (slot id, preferred year), "B": ...}; the years depend on today's date. The NOA
    slots only: the optional P and I have no year."""
    view = client.get(f"/api/apply/{token}").json()
    return {s["slot"]: (s["id"], s["years"][0]) for s in view["members"][0]["slots"] if s["years"]}


def send_batch(client, token, *contents, names=None):
    names = names or [f"file{n}.pdf" for n in range(len(contents))]
    files = [
        ("files", (name, data, "application/octet-stream"))
        for name, data in zip(names, contents, strict=True)
    ]
    return client.post(f"/api/apply/{token}/batch", files=files)


def confirm(client, token, batch_id, assignments):
    body = {"assignments": [{"document": d, "slot_id": s} for d, s in assignments.items()]}
    return client.post(f"/api/apply/{token}/batch/{batch_id}/confirm", json=body)


def test_batch_is_offered_only_to_a_single_adult(tmp_path):
    client, _, agency_id, _ = make_env(tmp_path)
    one = new_application(client, agency_id)
    two = new_application(client, agency_id, adults=2)
    assert client.get(f"/api/apply/{one}").json()["batch_available"] is True
    assert client.get(f"/api/apply/{two}").json()["batch_available"] is False
    response = send_batch(client, two, b"%PDF- first noa 2024")
    assert response.status_code == 422 and "one adult" in response.json()["detail"]


def test_batch_proposes_slots_in_a_sorted_table_and_confirming_fills_them(tmp_path):
    client, factory, agency_id, _ = make_env(tmp_path)
    token = new_application(client, agency_id)
    (a_id, a_year), (b_id, b_year) = slot_years(client, token)["A"], slot_years(client, token)["B"]

    response = send_batch(
        client,
        token,
        b"%PDF- t4",
        f"%PDF- first noa {b_year}".encode(),
        f"%PDF- first noa {a_year}".encode(),
        b"%PDF- first noa 2019",
    )
    assert response.status_code == 200, response.text
    proposal = response.json()
    rows = proposal["documents"]

    # Sorted: slot A, slot B, the NOA that fits no slot, then the T4.
    assert [row["proposed_slot_id"] for row in rows] == [a_id, b_id, None, None]
    assert [row["reason"] for row in rows] == ["matches", "matches", "wrong_year", "not_noa"]
    assert rows[0]["label"] == f"Notice of Assessment, tax year {a_year}"
    assert rows[3]["label"] == "T4 slip" and rows[3]["note"].startswith('Set to "Don\'t use".')
    assert rows[0]["pages"] == [{"index": 2, "file_name": "file2.pdf", "page_in_file": 1}]

    answers = {row["index"]: row["proposed_slot_id"] for row in rows}
    result = confirm(client, token, proposal["batch_id"], answers)
    assert result.status_code == 200, result.text
    assert [(r["slot"], r["status"]) for r in result.json()["results"]] == [
        ("A", "ok"),
        ("B", "ok"),
    ]

    # The slots now hold the documents, exactly as if uploaded one by one.
    slots = client.get(f"/api/apply/{token}").json()["members"][0]["slots"]
    assert [s["document"] and s["document"]["status"] for s in slots] == ["ok", "ok", None, None]
    with factory() as db:
        actions = [a.action for a in db.scalars(select(models.AuditLog))]
    assert "batch_uploaded" in actions and "batch_confirmed" in actions
    assert actions.count("document_uploaded") == 2


def test_a_file_chosen_twice_is_flagged_as_a_duplicate_and_left_out(tmp_path):
    client, factory, agency_id, _ = make_env(tmp_path)
    token = new_application(client, agency_id)
    a_id, a_year = slot_years(client, token)["A"]
    noa = f"%PDF- first noa {a_year}".encode()
    names = ["noa.pdf", "t4.pdf", "a copy.pdf"]
    response = send_batch(client, token, noa, b"%PDF- t4", noa, names=names)
    assert response.status_code == 200, response.text
    proposal = response.json()
    rows = proposal["documents"]

    # Last in the table, with no slot proposed, labelled as what it is, and named.
    assert [row["reason"] for row in rows] == ["matches", "not_noa", "duplicate"]
    duplicate = rows[2]
    assert duplicate["proposed_slot_id"] is None
    assert duplicate["label"] == f"Notice of Assessment, tax year {a_year}"
    assert duplicate["note"] == "The same pages as noa.pdf, so it's set to \"Don't use\"."
    assert duplicate["pages"] == [{"index": 2, "file_name": "a copy.pdf", "page_in_file": 1}]

    # Left out, it isn't added: slot A gets one document.
    answers = {row["index"]: row["proposed_slot_id"] for row in rows}
    result = confirm(client, token, proposal["batch_id"], answers)
    assert [r["slot"] for r in result.json()["results"]] == ["A"]
    with factory() as db:
        uploaded = db.scalars(
            select(models.AuditLog).where(models.AuditLog.action == "batch_uploaded")
        ).one()
    assert uploaded.after["duplicates"] == 1


def test_applicant_corrections_go_through_the_usual_check_and_are_logged(tmp_path):
    client, factory, agency_id, _ = make_env(tmp_path)
    token = new_application(client, agency_id)
    a_id, a_year = slot_years(client, token)["A"]
    proposal = send_batch(
        client, token, f"%PDF- first noa {a_year}".encode(), b"%PDF- first noa 2019"
    ).json()
    by_reason = {row["reason"]: row["index"] for row in proposal["documents"]}

    # The applicant puts the 2019 notice in slot A and leaves the right one out.
    answers = {by_reason["matches"]: None, by_reason["wrong_year"]: a_id}
    [result] = confirm(client, token, proposal["batch_id"], answers).json()["results"]
    assert result["status"] == "warning" and "2019" in result["messages"][0]

    with factory() as db:
        row = db.scalars(
            select(models.AuditLog).where(models.AuditLog.action == "batch_confirmed")
        ).one()
    wrong_year = row.before[str(by_reason["wrong_year"])]
    assert wrong_year == {"type": "noa", "tax_year": 2019, "pages": 1, "slot": None}
    assert row.after[str(by_reason["wrong_year"])] == "A"


def test_an_noa_and_its_reassessment_both_go_in_and_the_reassessment_is_current(tmp_path):
    client, _, agency_id, _ = make_env(tmp_path)
    token = new_application(client, agency_id)
    a_id, a_year = slot_years(client, token)["A"]
    proposal = send_batch(
        client,
        token,
        f"%PDF- first reassessment {a_year}".encode(),
        f"%PDF- first noa {a_year}".encode(),
    ).json()
    assert [row["proposed_slot_id"] for row in proposal["documents"]] == [a_id, a_id]
    answers = {row["index"]: a_id for row in proposal["documents"]}
    results = confirm(client, token, proposal["batch_id"], answers).json()["results"]
    assert [r["index"] for r in results] == [1, 0]  # the NOA first, the reassessment last


@pytest.mark.parametrize(
    "answers, problem",
    [
        ({0: None}, "every document"),  # document 1 has no answer
        ({0: None, 1: 999_999}, "isn't part of this application"),
    ],
)
def test_confirm_refuses_incomplete_or_foreign_answers(tmp_path, answers, problem):
    client, _, agency_id, _ = make_env(tmp_path)
    token = new_application(client, agency_id)
    proposal = send_batch(client, token, b"%PDF- t4", b"%PDF- first noa 2019").json()
    response = confirm(client, token, proposal["batch_id"], answers)
    assert response.status_code == 422 and problem in response.json()["detail"]


def test_a_batch_is_confirmed_once_and_only_through_its_own_link(tmp_path):
    client, _, agency_id, _ = make_env(tmp_path)
    token = new_application(client, agency_id)
    other = new_application(client, agency_id)
    proposal = send_batch(client, token, b"%PDF- t4").json()

    assert confirm(client, other, proposal["batch_id"], {0: None}).status_code == 404
    assert client.get(f"/api/apply/{other}/batch/{proposal['batch_id']}").status_code == 404
    assert confirm(client, token, proposal["batch_id"], {0: None}).status_code == 200
    again = confirm(client, token, proposal["batch_id"], {0: None})
    assert again.status_code == 422 and "already" in again.json()["detail"]


def test_a_broken_page_classifier_is_our_failure_not_the_applicants(tmp_path, caplog):
    client, _, agency_id, _ = make_env(tmp_path, classifier=BrokenPageClassifier())
    token = new_application(client, agency_id)
    response = send_batch(client, token, b"%PDF- first noa 2024")
    assert response.status_code == 503 and "each slot" in response.json()["detail"]
    assert "model server down" not in response.text  # the reason is for the server's log
    assert "Batch sort failed: ConnectError: model server down" in caplog.text


def jpeg(width=600, height=800) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="JPEG")
    return buffer.getvalue()


def test_thumbnails_show_each_page_to_its_own_application_only(tmp_path):
    client, _, agency_id, _ = make_env(tmp_path)
    token = new_application(client, agency_id)
    other = new_application(client, agency_id)
    proposal = send_batch(client, token, jpeg(), names=["IMG_0001.jpg"]).json()
    url = f"/api/apply/{token}/batch/{proposal['batch_id']}/pages/0/thumbnail"

    response = client.get(url)
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    assert max(Image.open(io.BytesIO(response.content)).size) <= 320
    assert client.get(url.replace("/pages/0/", "/pages/5/")).status_code == 404
    assert client.get(url.replace(token, other)).status_code == 404


# ---------------------------------------------------------------------------
# What a batch keeps: files deleted at confirmation, unconfirmed batches after 7 days
# ---------------------------------------------------------------------------


def stored_batch(factory, batch_id):
    with factory() as db:
        batch = db.get(models.UploadBatch, batch_id)
        return batch, batch.application


def audit_rows(factory, action):
    with factory() as db:
        return db.scalars(select(models.AuditLog).where(models.AuditLog.action == action)).all()


def test_confirming_deletes_the_batch_files_and_keeps_an_audit_row_only(tmp_path):
    client, factory, agency_id, settings = make_env(tmp_path)
    token = new_application(client, agency_id)
    a_id, a_year = slot_years(client, token)["A"]
    proposal = send_batch(
        client, token, f"%PDF- first noa {a_year}".encode(), b"%PDF- t4", names=["mine.pdf", "x"]
    ).json()
    batch, application = stored_batch(factory, proposal["batch_id"])
    folder = batch_folder(batch, application, settings.storage_dir)
    assert len(list(folder.iterdir())) == 2

    by_reason = {row["reason"]: row["index"] for row in proposal["documents"]}
    answers = {by_reason["matches"]: a_id, by_reason["not_noa"]: None}  # the T4: "Don't use"
    assert confirm(client, token, proposal["batch_id"], answers).status_code == 200

    # The batch's files are gone; the NOA lives on in its slot, as its own copy.
    assert not folder.exists()
    [document_file] = (settings.storage_dir / str(agency_id)).rglob("*.pdf")
    assert document_file.read_bytes() == f"%PDF- first noa {a_year}".encode()
    batch, _ = stored_batch(factory, proposal["batch_id"])
    assert (batch.status, batch.files, batch.pages, batch.documents) == ("confirmed", [], [], [])
    [deleted] = audit_rows(factory, "batch_files_deleted")
    assert deleted.after == {"files": 2, "pages": 2, "not_used": [by_reason["not_noa"]]}
    assert "mine.pdf" not in json.dumps(
        [deleted.after, audit_rows(factory, "batch_confirmed")[0].before]
    )

    url = f"/api/apply/{token}/batch/{proposal['batch_id']}"
    assert client.get(f"{url}/pages/0/thumbnail").status_code == 404
    assert client.get(url).json()["documents"] == []


def make_old(factory, batch_id, days):
    with factory() as db:
        batch = db.get(models.UploadBatch, batch_id)
        batch.created_at = datetime.now(UTC) - timedelta(days=days)
        db.commit()


def test_an_unconfirmed_batch_is_deleted_after_7_days(tmp_path):
    client, factory, agency_id, settings = make_env(tmp_path)
    token = new_application(client, agency_id)
    old = send_batch(client, token, b"%PDF- t4").json()["batch_id"]
    recent = send_batch(client, token, b"%PDF- t4").json()["batch_id"]
    make_old(factory, old, days=8)
    make_old(factory, recent, days=6)

    with factory() as db:
        assert purge_expired_batches(db, settings.storage_dir, settings.batch_keep_days) == 1
    batch, application = stored_batch(factory, old)
    assert (batch.status, batch.files, batch.documents) == ("expired", [], [])
    assert not batch_folder(batch, application, settings.storage_dir).exists()
    [expired] = audit_rows(factory, "batch_expired")
    assert expired.actor == "system" and expired.after["files"] == 1

    response = confirm(client, token, old, {0: None})
    assert response.status_code == 422 and "deleted after 7 days" in response.json()["detail"]
    assert stored_batch(factory, recent)[0].status == "proposed"  # 6 days: still there


def test_opening_an_old_batch_deletes_it_even_before_the_hourly_clean_up(tmp_path):
    client, factory, agency_id, settings = make_env(tmp_path)
    token = new_application(client, agency_id)
    batch_id = send_batch(client, token, jpeg()).json()["batch_id"]
    make_old(factory, batch_id, days=8)

    url = f"/api/apply/{token}/batch/{batch_id}"
    assert client.get(f"{url}/pages/0/thumbnail").status_code == 404
    view = client.get(url).json()
    assert (view["status"], view["documents"]) == ("expired", [])
    batch, application = stored_batch(factory, batch_id)
    assert not batch_folder(batch, application, settings.storage_dir).exists()


def test_the_app_deletes_old_batches_when_it_starts(tmp_path):
    client, factory, agency_id, settings = make_env(tmp_path)
    token = new_application(client, agency_id)
    batch_id = send_batch(client, token, b"%PDF- t4").json()["batch_id"]
    make_old(factory, batch_id, days=8)
    with client:  # runs the app's startup
        assert stored_batch(factory, batch_id)[0].status == "expired"


# ---------------------------------------------------------------------------
# End to end with the real rules: one PDF holding two notices, plus a T4
# ---------------------------------------------------------------------------


def test_real_rules_sort_split_and_check_a_batch(tmp_path):
    client, _, agency_id, _ = make_env(
        tmp_path, verifier=RulesVerifier(), classifier=RulesPageClassifier()
    )
    token = new_application(client, agency_id)
    (a_id, a_year), (b_id, b_year) = slot_years(client, token)["A"], slot_years(client, token)["B"]
    rng, fake = random.Random(5), make_faker(5)
    t4 = negatives.build_t4(rng, make_person(fake, rng), b_year, fake)

    both = pdf_bytes(noa_document(a_year, pages=3), noa_document(b_year, seed=2))
    proposal = send_batch(client, token, both, pdf_bytes(t4), names=["notices.pdf", "t4.pdf"])
    rows = proposal.json()["documents"]
    assert [(r["proposed_slot_id"], len(r["pages"])) for r in rows] == [
        (a_id, 3),
        (b_id, 2),
        (None, 1),
    ]

    answers = {row["index"]: row["proposed_slot_id"] for row in rows}
    results = confirm(client, token, proposal.json()["batch_id"], answers).json()["results"]
    assert [(r["slot"], r["status"], r["messages"]) for r in results] == [
        ("A", "ok", []),
        ("B", "ok", []),
    ]


def test_a_proof_of_income_statement_goes_to_slot_p_and_ids_to_one_upload(tmp_path):
    """Decision 78. The rules name the statement, so it's proposed for slot P. Nothing recognises
    an ID, so it is "unmatched", and the applicant chooses slot I; two documents put in slot I go
    in as one upload, so neither replaces the other. Neither optional slot is checked."""
    client, factory, agency_id, _ = make_env(
        tmp_path, verifier=RulesVerifier(), classifier=RulesPageClassifier()
    )
    token = new_application(client, agency_id)
    a_id, a_year = slot_years(client, token)["A"]
    slots = {
        s["slot"]: s["id"] for s in client.get(f"/api/apply/{token}").json()["members"][0]["slots"]
    }
    rng, fake = random.Random(6), make_faker(6)
    statement = negatives.build_proof_of_income(rng, make_person(fake, rng), a_year)
    # Stand-ins for two ID documents: pages nothing recognises (we never make test IDs).
    first_id, second_id = negatives.build_invoice(rng, fake), negatives.build_invoice(rng, fake)

    proposal = send_batch(
        client,
        token,
        pdf_bytes(noa_document(a_year)),
        pdf_bytes(statement),
        pdf_bytes(first_id),
        pdf_bytes(second_id),
        names=["noa.pdf", "statement.pdf", "id-1.pdf", "id-2.pdf"],
    ).json()
    rows = proposal["documents"]
    assert [(r["proposed_slot_id"], r["reason"]) for r in rows] == [
        (a_id, "matches"),
        (slots["P"], "matches"),
        (None, "unmatched"),
        (None, "unmatched"),
    ]
    assert rows[1]["label"] == "Proof of Income Statement" and rows[1]["note"] is None
    assert "ID or status document" in rows[2]["note"]
    assert [(s["slot"], s["required"]) for s in proposal["slots"]] == [
        ("A", True),
        ("B", True),
        ("P", False),
        ("I", False),
    ]

    answers = {row["index"]: row["proposed_slot_id"] for row in rows}
    answers[rows[2]["index"]] = answers[rows[3]["index"]] = slots["I"]
    results = confirm(client, token, proposal["batch_id"], answers).json()["results"]
    assert [(r["slot"], r["slot_name"], r["documents"], r["status"]) for r in results] == [
        ("A", "Slot A", [rows[0]["index"]], "ok"),
        ("I", "ID or status document", [rows[2]["index"], rows[3]["index"]], "ok"),
        ("P", "Proof of Income Statement", [rows[1]["index"]], "ok"),
    ]
    with factory() as db:
        id_document = db.get(models.Document, results[1]["document_id"])
        assert (len(id_document.files), id_document.checks) == (2, [])
        assert db.get(models.Document, results[2]["document_id"]).checks == []


def test_unmatched_and_not_needed_are_told_apart():
    """A document the rules named (a T4, a letter) isn't needed; one nothing named may be an ID,
    even when the model guessed a type for it (gemma3:4b called an invoice a tax document)."""
    options = [SlotOption(1, "A", [2024]), SlotOption(2, "P", []), SlotOption(3, "I", [])]
    t4 = GroupedDocument([page(0, "other_cra", "not_noa", looks_like="T4 slip")])
    letter = GroupedDocument([page(0, "other", "not_noa", looks_like="letter")])
    unknown = GroupedDocument([page(0, "other", "not_noa", looks_like=MODEL_NOT_NOA)])
    guessed = GroupedDocument([page(0, "other_cra", "not_noa", looks_like=MODEL_NOT_NOA)])
    blank = GroupedDocument([page(0, "other", "not_noa", looks_like=BLANK_PAGE)])
    statement = GroupedDocument(
        [page(0, "other_cra", "not_noa", looks_like="Proof of Income Statement")]
    )
    assert propose_slot(t4, options) == (None, "not_noa")
    assert propose_slot(letter, options) == (None, "not_noa")
    assert propose_slot(unknown, options) == (None, "unmatched")
    assert propose_slot(guessed, options) == (None, "unmatched")
    assert propose_slot(blank, options) == (None, "unmatched")
    assert propose_slot(statement, options) == (2, "matches")
    assert propose_slot(statement, options[:1]) == (None, "not_noa")  # no slot P: not needed


# ---------------------------------------------------------------------------
# iPhone photos (HEIC, the camera's default; decision 63)
# ---------------------------------------------------------------------------


def iphone_photo(document: pymupdf.Document, page_number: int) -> bytes:
    """A page as an iPhone stores it: HEIC, the pixels sideways with a rotation tag saying
    "turn 90 degrees clockwise to view" (orientation 6), and a location."""
    pixmap = document[page_number].get_pixmap(dpi=200)
    upright = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    sideways = upright.rotate(90, expand=True)  # counter-clockwise, as the sensor saw it
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6
    exif[ExifTags.Base.Make] = "Apple"
    exif[ExifTags.IFD.GPSInfo] = {ExifTags.GPS.GPSLatitudeRef: "N"}
    buffer = io.BytesIO()
    sideways.save(buffer, format="HEIF", exif=exif.tobytes(), quality=90)
    return buffer.getvalue()


def test_heic_is_recognised_from_its_contents():
    assert detect_type(b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00") == ("image/heic", ".heic")
    assert detect_type(b"\x00\x00\x00\x18ftypmif1\x00\x00\x00\x00") == ("image/heic", ".heic")
    with pytest.raises(UploadRejected, match="PDF, JPEG, PNG and HEIC"):
        detect_type(b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00")  # an MP4 video


def test_a_damaged_heic_is_refused_politely(tmp_path):
    with pytest.raises(UploadRejected, match="couldn't be opened"):
        store_files([b"\x00\x00\x00\x18ftypheic" + b"\x00" * 64], tmp_path, 10**6, 5)


def test_an_iphone_photo_is_accepted_upright_and_without_its_location(tmp_path):
    client, factory, agency_id, settings = make_env(tmp_path, verifier=RulesVerifier())
    token = new_application(client, agency_id)
    a_id, a_year = slot_years(client, token)["A"]
    notice = noa_document(a_year)
    files = [
        ("files", (f"IMG_000{n}.HEIC", iphone_photo(notice, n), "image/heic")) for n in range(2)
    ]

    response = client.post(f"/api/apply/{token}/slots/{a_id}/upload", files=files)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "ok" and response.json()["detected_year"] == a_year

    with factory() as db:
        stored = db.scalars(select(models.DocumentFile)).all()
        folder = settings.storage_dir / str(agency_id)
        for item in stored:
            assert item.content_type == "image/jpeg" and item.stored_name.endswith(".jpg")
            [path] = folder.rglob(item.stored_name)
            with Image.open(path) as image:
                assert image.format == "JPEG"
                assert image.height > image.width  # upright portrait page
                assert ExifTags.IFD.GPSInfo not in image.getexif()  # no location
                assert ExifTags.Base.Orientation not in image.getexif()


# ---------------------------------------------------------------------------
# Every photo loses its metadata, not only iPhone HEICs (decision 66)
# ---------------------------------------------------------------------------


def camera_exif() -> Image.Exif:
    """What a phone writes: a rotation tag ("turn 90 degrees clockwise to view"), the camera
    and a location."""
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6
    exif[ExifTags.Base.Make] = "Apple"
    exif[ExifTags.IFD.GPSInfo] = {ExifTags.GPS.GPSLatitudeRef: "N"}
    return exif


def sideways_page() -> Image.Image:
    upright = Image.new("RGB", (600, 800), "white")  # a portrait page
    return upright.rotate(90, expand=True)  # stored sideways, as the sensor saw it


def photo_with_metadata(image_format: str) -> bytes:
    buffer = io.BytesIO()
    if image_format == "JPEG":
        sideways_page().save(
            buffer,
            format="JPEG",
            exif=camera_exif().tobytes(),
            comment=b"Jane Doe's notice",
            xmp=b"<x:xmpmeta>Jane Doe</x:xmpmeta>",
        )
    else:
        text = PngImagePlugin.PngInfo()
        text.add_text("Author", "Jane Doe")
        sideways_page().save(buffer, format="PNG", exif=camera_exif().tobytes(), pnginfo=text)
    return buffer.getvalue()


def test_a_jpeg_loses_its_metadata_but_not_a_single_pixel(tmp_path):
    original = photo_with_metadata("JPEG") + b"an iPhone's extra picture after the end"
    with Image.open(io.BytesIO(original)) as before:  # the test photo really has it all
        assert ExifTags.IFD.GPSInfo in before.getexif() and "comment" in before.info
        pixels = before.tobytes()

    [stored] = store_files([original], tmp_path, 10**7, 5)
    data = stored.path.read_bytes()
    assert b"Jane Doe" not in data and b"extra picture" not in data
    with Image.open(stored.path) as image:
        assert image.tobytes() == pixels  # not saved again: the checkers see the same photo
        assert dict(image.getexif()) == {ExifTags.Base.Orientation: 6}  # only the rotation
        upright = ImageOps.exif_transpose(image)
        assert upright.height > upright.width  # so it still shows upright
        assert not set(image.info) & {"comment", "xmp", "XML:com.adobe.xmp", "icc_profile"}


def test_a_png_is_stored_upright_without_metadata(tmp_path):
    [stored] = store_files([photo_with_metadata("PNG")], tmp_path, 10**7, 5)
    with Image.open(stored.path) as image:
        assert image.format == "PNG"
        assert image.height > image.width  # turned upright (lossless for a PNG)
        assert len(image.getexif()) == 0  # no location, camera or rotation tag
        assert not set(image.info) & {"exif", "Author"}


def test_a_png_keeps_its_transparency(tmp_path):
    buffer = io.BytesIO()
    Image.new("RGBA", (40, 40), (255, 255, 255, 0)).save(buffer, format="PNG")
    [stored] = store_files([buffer.getvalue()], tmp_path, 10**7, 5)
    with Image.open(stored.path) as image:
        assert image.mode == "RGBA" and image.getpixel((0, 0))[3] == 0


def test_a_damaged_jpeg_is_refused_politely(tmp_path):
    with pytest.raises(UploadRejected, match="couldn't be opened"):
        store_files([b"\xff\xd8\xff\xe0" + b"\x00" * 64], tmp_path, 10**6, 5)


def test_batch_photos_lose_their_metadata_too(tmp_path):
    client, factory, agency_id, settings = make_env(tmp_path)
    token = new_application(client, agency_id)
    batch_id = send_batch(client, token, photo_with_metadata("JPEG"), names=["IMG.jpg"]).json()[
        "batch_id"
    ]
    batch, application = stored_batch(factory, batch_id)
    [path] = batch_folder(batch, application, settings.storage_dir).iterdir()
    with Image.open(path) as image:
        assert ExifTags.IFD.GPSInfo not in image.getexif() and "comment" not in image.info


# ---------------------------------------------------------------------------
# One PDF per slot, made on request, to download or open (decision 68)
# ---------------------------------------------------------------------------


class PdfTextVerifier:
    """Reads "noa 2024" or "reassessment 2024" from a real PDF's text; a photo is an NOA for
    `photo_year`."""

    name = "pdf-text"

    def __init__(self, photo_year):
        self.photo_year = photo_year

    def check(self, files):
        if files[0].suffix == ".pdf":
            with pymupdf.open(files[0]) as document:
                words = document[0].get_text().split()
        else:
            words = ["noa", str(self.photo_year)]
        kind = DocumentClass.REASSESSMENT if "reassessment" in words else DocumentClass.NOA
        return CheckResult(
            backend=self.name,
            source=Source.TEXT_LAYER,
            document_class=kind,
            tax_year=int(words[-1]),
            complete=True,
            readable=True,
        )

    def describe(self):
        return {"backend": self.name}


def text_pdf(text: str) -> bytes:
    document = pymupdf.open()
    document.new_page().insert_text((72, 72), text)
    return document.tobytes()


def upload_to(client, token, slot_id, *files):
    return client.post(
        f"/api/apply/{token}/slots/{slot_id}/upload",
        files=[("files", (name, data, "application/octet-stream")) for name, data in files],
    )


def pdf_env(tmp_path):
    client, factory, agency_id, settings = make_env(tmp_path, verifier=PdfTextVerifier(0))
    token = new_application(client, agency_id)
    a_id, a_year = slot_years(client, token)["A"]
    client.app.state.lintel.fast_verifier.photo_year = a_year
    return client, factory, settings, token, a_id, a_year


def test_the_slot_pdf_holds_the_photos_as_they_are_turned_upright(tmp_path):
    client, factory, settings, token, a_id, a_year = pdf_env(tmp_path)
    photos = [("IMG_1.jpg", photo_with_metadata("JPEG")), ("IMG_2.jpg", jpeg(500, 700))]
    assert upload_to(client, token, a_id, *photos).json()["status"] == "ok"

    response = client.get(f"/api/apply/{token}/slots/{a_id}/pdf")
    assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == (
        f'attachment; filename="notice-of-assessment-{a_year}.pdf"'
    )
    with factory() as db:
        stored = sorted(db.scalars(select(models.DocumentFile)).all(), key=lambda f: f.page_order)
        originals = [next(settings.storage_dir.rglob(f.stored_name)).read_bytes() for f in stored]

    with pymupdf.open(stream=response.content) as pdf:
        assert pdf.page_count == 2
        assert all(page.rect.height > page.rect.width for page in pdf)  # both upright
        for page, original in zip(pdf, originals, strict=True):
            [image] = page.get_images()
            assert pdf.extract_image(image[0])["image"] == original  # byte for byte
        assert pdf.metadata["author"] == ""
        assert pdf.metadata["title"] == f"Notice of Assessment, tax year {a_year}"


def test_an_noa_and_its_reassessment_share_one_pdf_but_keep_their_own_checks(tmp_path):
    client, factory, _, token, a_id, a_year = pdf_env(tmp_path)
    upload_to(client, token, a_id, ("noa.pdf", text_pdf(f"noa {a_year}")))
    upload_to(client, token, a_id, ("re.pdf", text_pdf(f"reassessment {a_year}")))

    with pymupdf.open(stream=client.get(f"/api/apply/{token}/slots/{a_id}/pdf").content) as pdf:
        assert [page.get_text().split() for page in pdf] == [
            ["noa", str(a_year)],
            ["reassessment", str(a_year)],
        ]
    with factory() as db:  # still two documents, each with its own check
        documents = db.scalars(select(models.Document)).all()
        assert [(d.status, len(d.checks)) for d in documents] == [("replaced", 1), ("current", 1)]


def test_slot_pdfs_go_only_to_the_applicant_and_their_agency(tmp_path):
    client, _, settings, token, a_id, a_year = pdf_env(tmp_path)
    b_id = slot_years(client, token)["B"][0]
    other = new_application(client, client.get("/api/agencies").json()[0]["id"])
    upload_to(client, token, a_id, ("noa.pdf", text_pdf(f"noa {a_year}")))

    assert client.get(f"/api/apply/{other}/slots/{a_id}/pdf").status_code == 404
    assert client.get(f"/api/apply/{token}/slots/{b_id}/pdf").status_code == 404  # empty slot

    url = f"/api/caseworker/slots/{a_id}/pdf"
    assert client.get(url).status_code == 401  # not signed in
    client.post("/api/auth/login", json={"username": "riley.alberta", "password": PASSWORD})
    assert client.get(url).status_code == 404  # another agency: "not found"
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "casey.ontario", "password": PASSWORD})
    response = client.get(url)
    assert response.status_code == 200 and response.headers["content-disposition"].startswith(
        "inline;"
    )


def test_each_caseworker_download_leaves_one_audit_row(tmp_path):
    client, factory, _, token, a_id, a_year = pdf_env(tmp_path)
    upload_to(client, token, a_id, ("noa.pdf", text_pdf(f"noa {a_year}")))
    with factory() as db:
        document = db.scalars(select(models.Document)).one()
        document_id, file_id = document.id, document.files[0].id
    slot_url = f"/api/caseworker/slots/{a_id}/pdf"
    file_url = f"/api/caseworker/documents/{document_id}/files/{file_id}"

    assert client.get(f"/api/apply/{token}/slots/{a_id}/pdf").status_code == 200  # applicant
    client.post("/api/auth/login", json={"username": "riley.alberta", "password": PASSWORD})
    assert client.get(slot_url).status_code == 404 and client.get(file_url).status_code == 404
    assert audit_rows(factory, "caseworker_download") == []  # nothing was sent, nothing logged

    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "casey.ontario", "password": PASSWORD})
    for url in (slot_url, slot_url, file_url):
        assert client.get(url).status_code == 200
    rows = audit_rows(factory, "caseworker_download")
    assert [(row.target_type, row.target_id, row.after) for row in rows] == [
        ("slot", a_id, {"documents": [document_id]}),
        ("slot", a_id, {"documents": [document_id]}),
        ("document", document_id, {"file_id": file_id}),
    ]
    assert len({row.actor for row in rows}) == 1 and rows[0].actor.startswith("caseworker:")
