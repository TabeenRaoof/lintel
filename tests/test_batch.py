"""
Batch upload (decision 62): page labels, grouping in plain code, slot proposals, the confirm step;
and iPhone photos (HEIC, decision 63).
"""

import io
import json
import random
from pathlib import Path

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import ExifTags, Image
from sqlalchemy import select

from lintel.app import models
from lintel.app.batch import SlotOption, propose_slot
from lintel.app.config import Settings
from lintel.app.db import Base, make_engine, make_session_factory
from lintel.app.main import create_app
from lintel.app.seed import seed
from lintel.app.storage import UploadRejected, detect_type, store_files
from lintel.generator import negatives
from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.noa import NoaSpec, build_noa
from lintel.verification.contract import CheckResult, DocumentClass, Source
from lintel.verification.grouping import group_pages
from lintel.verification.pages import (
    PAGE_SCHEMA,
    BatchFile,
    PageReading,
    PageRole,
    PageType,
    RulesPageClassifier,
    VisionPageClassifier,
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


def test_other_documents_group_by_kind_and_never_with_a_notice():
    pages = [
        page(0, "other_cra", "not_noa", looks_like="T4 slip", page_in_file=1),
        page(0, "other_cra", "not_noa", looks_like="T4 slip", page_in_file=2),
        page(1, role="first_page", year=2024),
    ]
    documents = group_pages(pages, [PDF, PHOTO])
    assert sizes(documents) == [2, 1]
    assert documents[0].looks_like == "T4 slip" and documents[1].is_noa


def test_a_reassessment_page_makes_the_document_a_reassessment():
    pages = [
        page(0, "reassessment", "first_page", 2023, page_in_file=1),
        page(0, "noa", "other_page", 2023, page_in_file=2),  # page 3: just the "Tax year" box
    ]
    [document] = group_pages(pages, [PDF])
    assert document.doc_type == PageType.REASSESSMENT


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
    assert len(requests[0]["messages"][0]["images"]) == 1
    assert [(p.page_in_file, p.doc_type) for p in pages] == [
        (1, PageType.HOUSING_LETTER),
        (2, PageType.HOUSING_LETTER),
    ]
    assert pages[0].looks_like == "letter from a housing office"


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
    """{"A": (slot id, preferred year), "B": ...}; the years depend on today's date."""
    view = client.get(f"/api/apply/{token}").json()
    return {s["slot"]: (s["id"], s["years"][0]) for s in view["members"][0]["slots"]}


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
    assert rows[3]["label"] == "T4 slip" and rows[3]["note"] == "Not needed for this application."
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
    assert [s["document"]["status"] for s in slots] == ["ok", "ok"]
    with factory() as db:
        actions = [a.action for a in db.scalars(select(models.AuditLog))]
    assert "batch_uploaded" in actions and "batch_confirmed" in actions
    assert actions.count("document_uploaded") == 2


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
    assert row.before[str(by_reason["wrong_year"])] is None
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


def test_a_broken_page_classifier_is_our_failure_not_the_applicants(tmp_path):
    client, _, agency_id, _ = make_env(tmp_path, classifier=BrokenPageClassifier())
    token = new_application(client, agency_id)
    response = send_batch(client, token, b"%PDF- first noa 2024")
    assert response.status_code == 503 and "each slot" in response.json()["detail"]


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
