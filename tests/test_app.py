"""
Tests for the portal API: applicant flow, caseworker flow, agency isolation (guardrail 8), audit.

A fake checker reads its answer from the uploaded bytes, so no OCR or model is needed.
"""

from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from lintel.app import models, services, worker
from lintel.app.config import Settings
from lintel.app.db import Base, make_engine, make_session_factory
from lintel.app.main import create_app
from lintel.app.seed import seed
from lintel.verification.contract import CheckResult, DocumentClass, Source

PASSWORD = "correct-horse-battery"


class FakeVerifier:
    """Answers from the file's bytes: b'%PDF- noa 2024' -> an NOA for 2024; b'%PDF- t4' -> T4."""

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
        year = int(text.split()[-1])
        return CheckResult(
            backend=self.name,
            source=Source.TEXT_LAYER,
            document_class=kind,
            tax_year=year,
            complete=True,
            readable=True,
        )

    def describe(self):
        return {"backend": "fake"}


def pdf(text: str) -> bytes:
    return f"%PDF- {text}".encode()


@pytest.fixture
def env(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path}/test.db",
        storage_dir=tmp_path / "uploads",
        session_secret="test-secret",
    )
    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    seed(factory, PASSWORD)
    app = create_app(settings, fast_verifier=FakeVerifier(), create_tables=False)
    with factory() as db:
        agencies = {a.province: a.id for a in db.scalars(select(models.Agency))}
    return {"app": app, "factory": factory, "agencies": agencies, "settings": settings}


def new_client(env) -> TestClient:
    return TestClient(env["app"])


def create_application(client, agency_id, members=None):
    members = members or [{"full_name": "Pat Example", "date_of_birth": "1980-03-04"}]
    response = client.post(
        "/api/applications",
        json={
            "agency_id": agency_id,
            "contact_name": "Pat Example",
            "members": members,
            "application_date": "2001-01-01",  # must be ignored: the server sets the date
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["token"]


def first_slot(client, token, slot="A"):
    view = client.get(f"/api/apply/{token}").json()
    return next(s for s in view["members"][0]["slots"] if s["slot"] == slot)


def upload(client, token, slot_id, *contents):
    files = [("files", (f"f{i}.pdf", c, "application/pdf")) for i, c in enumerate(contents)]
    return client.post(f"/api/apply/{token}/slots/{slot_id}/upload", files=files)


def login(client, username="casey.ontario", password=PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


# ---------------------------------------------------------------------------
# Applicant
# ---------------------------------------------------------------------------


def test_application_date_is_set_by_the_server_in_pacific_time(env):
    client = new_client(env)
    token = create_application(client, env["agencies"]["ON"])
    view = client.get(f"/api/apply/{token}").json()
    assert view["application_date"] == services.application_date_now().isoformat()
    assert view["application_date"] != "2001-01-01"


def test_pacific_date_at_a_canadian_evening():
    # 03:00 UTC on June 1 is 8 pm on May 31 in Vancouver: still May 31.
    assert services.application_date_now(datetime(2026, 6, 1, 3, 0, tzinfo=UTC)) == date(
        2026, 5, 31
    )


def test_only_adults_who_are_not_students_get_slots(env):
    client = new_client(env)
    token = create_application(
        client,
        env["agencies"]["ON"],
        members=[
            {"full_name": "Adult", "date_of_birth": "1980-01-01"},
            {"full_name": "Student", "date_of_birth": "2004-01-01", "full_time_student": True},
            {"full_name": "Child", "date_of_birth": "2015-01-01"},
        ],
    )
    members = client.get(f"/api/apply/{token}").json()["members"]
    # Two NOA slots, then the two optional ones (decision 78).
    assert [[s["slot"] for s in m["slots"]] for m in members] == [["A", "B", "P", "I"], [], []]
    assert [s["required"] for s in members[0]["slots"]] == [True, True, False, False]


def test_an_optional_slot_keeps_the_upload_without_a_check(env):
    """Slots P and I (decision 78): stored and made current like any upload, but never checked,
    so no warning, no check result and no verdict; a new upload replaces the old one, which is
    kept. The caseworker's queue counts the required slots only."""
    applicant = new_client(env)
    token = create_application(applicant, env["agencies"]["ON"])
    slot = first_slot(applicant, token, "I")
    assert (slot["label"], slot["required"], slot["years"]) == ("ID or status document", False, [])
    assert first_slot(applicant, token, "P")["label"] == "Proof of Income Statement"

    first = upload(applicant, token, slot["id"], pdf("t4")).json()  # a check would flag a T4
    assert (first["status"], first["messages"], first["detected_year"]) == ("ok", [], None)
    second = upload(applicant, token, slot["id"], pdf("t4 again")).json()
    assert first_slot(applicant, token, "I")["document"]["status"] == "ok"

    with env["factory"]() as db:
        kept = db.get(models.Document, first["document_id"])
        assert (kept.status, kept.checks) == ("replaced", [])
        assert db.get(models.Document, second["document_id"]).status == "current"
        uploaded = db.scalars(
            select(models.AuditLog).where(models.AuditLog.action == "document_uploaded")
        ).all()
        assert [row.after["checked"] for row in uploaded] == [False, False]
        assert not db.scalars(
            select(models.AuditLog).where(models.AuditLog.action == "verdict_fast")
        ).all()
        application_id = services.application_by_token(db, token).id

    caseworker = new_client(env)
    login(caseworker)
    detail = caseworker.get(f"/api/caseworker/applications/{application_id}").json()
    slots = {s["slot"]: s for s in detail["members"][0]["slots"]}
    assert list(slots) == ["A", "B", "P", "I"]
    assert slots["I"]["current"]["verdict"] == "not_checked"
    assert slots["I"]["current"]["fast"] is None
    row = next(r for r in caseworker.get("/api/caseworker/applications").json())
    assert (row["slots_needed"], row["slots_uploaded"]) == (2, 0)


def test_good_noa_passes(env):
    client = new_client(env)
    token = create_application(client, env["agencies"]["ON"])
    slot = first_slot(client, token, "A")  # slot A always needs Y-2
    year = slot["years"][0]
    response = upload(client, token, slot["id"], pdf(f"noa {year}"))
    assert response.json()["status"] == "ok"
    assert response.json()["messages"] == []


def test_wrong_year_warns_but_is_kept_by_default(env):
    client = new_client(env)
    token = create_application(client, env["agencies"]["ON"])
    slot = first_slot(client, token, "A")
    response = upload(client, token, slot["id"], pdf("noa 2019")).json()
    assert response["status"] == "warning"
    assert "2019" in response["messages"][0] and str(slot["years"][0]) in response["messages"][0]
    assert first_slot(client, token, "A")["document"]["status"] == "warning"  # kept, flagged


def test_t4_gets_a_not_an_noa_message_naming_it(env):
    client = new_client(env)
    token = create_application(client, env["agencies"]["ON"])
    slot = first_slot(client, token)
    message = upload(client, token, slot["id"], pdf("t4")).json()["messages"][0]
    assert "T4 slip" in message


def test_block_mode_keeps_the_failed_upload_out(env):
    with env["factory"]() as db:
        settings = db.get(models.AgencySettings, env["agencies"]["ON"])
        settings.block_on_fail = True
        db.commit()
    client = new_client(env)
    token = create_application(client, env["agencies"]["ON"])
    slot = first_slot(client, token)
    upload(client, token, slot["id"], pdf(f"noa {slot['years'][0]}"))  # good one first
    response = upload(client, token, slot["id"], pdf("noa 2019")).json()
    assert response["status"] == "blocked"
    assert first_slot(client, token)["document"]["status"] == "ok"  # the good one stays current


def test_reupload_replaces_and_is_logged(env):
    client = new_client(env)
    token = create_application(client, env["agencies"]["ON"])
    slot = first_slot(client, token)
    upload(client, token, slot["id"], pdf("noa 2019"))
    upload(client, token, slot["id"], pdf(f"noa {slot['years'][0]}"))
    with env["factory"]() as db:
        statuses = [
            d.status for d in db.scalars(select(models.Document).order_by(models.Document.id))
        ]
        actions = [a.action for a in db.scalars(select(models.AuditLog))]
    assert statuses == ["replaced", "current"]  # kept, not deleted
    assert "document_replaced" in actions


def test_uploads_are_checked_by_content_not_name(env):
    client = new_client(env)
    token = create_application(client, env["agencies"]["ON"])
    slot = first_slot(client, token)
    response = client.post(
        f"/api/apply/{token}/slots/{slot['id']}/upload",
        files=[("files", ("noa.pdf", b"MZ\x90\x00 not a pdf", "application/pdf"))],
    )
    assert response.status_code == 422


def test_bad_link_is_not_found(env):
    assert new_client(env).get("/api/apply/not-a-real-token").status_code == 404


# ---------------------------------------------------------------------------
# Caseworker
# ---------------------------------------------------------------------------


def test_login(env):
    client = new_client(env)
    assert login(client, password="wrong").status_code == 401
    assert client.get("/api/caseworker/applications").status_code == 401
    assert login(client).status_code == 200
    assert client.get("/api/auth/me").json()["agency"] == "Northbrook Housing Office"


def test_agency_isolation(env):
    """Guardrail 8: a caseworker can never see another agency's applications."""
    applicant = new_client(env)
    ontario_token = create_application(applicant, env["agencies"]["ON"])
    alberta_token = create_application(applicant, env["agencies"]["AB"])
    slot = first_slot(applicant, alberta_token)
    document_id = upload(applicant, alberta_token, slot["id"], pdf("noa 2019")).json()[
        "document_id"
    ]

    ontario = new_client(env)
    login(ontario, "casey.ontario")
    queue = ontario.get("/api/caseworker/applications").json()
    assert len(queue) == 1  # only the Ontario application

    with env["factory"]() as db:
        alberta_app = services.application_by_token(db, alberta_token)
        alberta_id = alberta_app.id
        file_id = db.get(models.Document, document_id).files[0].id

    # Every way in returns 404, as if the Alberta records didn't exist.
    assert ontario.get(f"/api/caseworker/applications/{alberta_id}").status_code == 404
    assert (
        ontario.post(
            f"/api/caseworker/documents/{document_id}/override",
            json={"decision": "accept", "note": "looks fine to me"},
        ).status_code
        == 404
    )
    assert (
        ontario.get(f"/api/caseworker/documents/{document_id}/files/{file_id}").status_code == 404
    )
    assert (
        ontario.post(
            f"/api/caseworker/applications/{alberta_id}/application-date",
            json={"application_date": "2026-01-01", "note": "test note"},
        ).status_code
        == 404
    )
    assert ontario_token  # the Ontario application exists and is visible


def test_override_needs_a_note_and_is_audited(env):
    applicant = new_client(env)
    token = create_application(applicant, env["agencies"]["ON"])
    slot = first_slot(applicant, token)
    document_id = upload(applicant, token, slot["id"], pdf("noa 2019")).json()["document_id"]

    caseworker = new_client(env)
    login(caseworker)
    url = f"/api/caseworker/documents/{document_id}/override"
    assert caseworker.post(url, json={"decision": "accept", "note": ""}).status_code == 422
    assert (
        caseworker.post(
            url, json={"decision": "accept", "note": "Applicant confirmed by phone"}
        ).status_code
        == 200
    )

    with env["factory"]() as db:
        application_id = services.application_by_token(db, token).id
    detail = caseworker.get(f"/api/caseworker/applications/{application_id}").json()
    current = detail["members"][0]["slots"][0]["current"]
    assert current["verdict"] == "accepted"
    assert current["overrides"][0]["note"] == "Applicant confirmed by phone"
    override_audit = [a for a in detail["audit"] if a["action"] == "override"][0]
    assert override_audit["before"] == {"verdict": "flagged"}
    assert override_audit["actor"].startswith("caseworker:")


def test_only_a_caseworker_can_change_the_application_date(env):
    applicant = new_client(env)
    token = create_application(applicant, env["agencies"]["ON"])
    # There is no applicant endpoint for it.
    assert applicant.post(
        f"/api/apply/{token}/application-date", json={"application_date": "2020-01-01"}
    ).status_code in (404, 405)

    with env["factory"]() as db:
        application_id = services.application_by_token(db, token).id
    caseworker = new_client(env)
    login(caseworker)
    url = f"/api/caseworker/applications/{application_id}/application-date"
    assert (
        caseworker.post(url, json={"application_date": "2026-03-01", "note": ""}).status_code == 422
    )
    response = caseworker.post(
        url,
        json={
            "application_date": "2026-03-01",
            "note": "Original paper application received March 1",
        },
    )
    assert response.json() == {"application_date": "2026-03-01"}
    audit = caseworker.get(f"/api/caseworker/applications/{application_id}").json()["audit"]
    change = [a for a in audit if a["action"] == "application_date_changed"][0]
    assert change["after"]["application_date"] == "2026-03-01"
    assert change["before"]["application_date"] == services.application_date_now().isoformat()


def test_queue_is_oldest_first(env):
    applicant = new_client(env)
    first = create_application(applicant, env["agencies"]["ON"])
    second = create_application(applicant, env["agencies"]["ON"])
    with env["factory"]() as db:
        older = services.application_by_token(db, second)
        older.application_date = date(2026, 1, 15)
        db.commit()
        older_id = older.id
    caseworker = new_client(env)
    login(caseworker)
    queue = caseworker.get("/api/caseworker/applications").json()
    assert queue[0]["id"] == older_id
    assert first


def test_reassessment_after_an_noa_for_the_same_year_is_flagged_as_a_pair(env):
    applicant = new_client(env)
    token = create_application(applicant, env["agencies"]["ON"])
    slot = first_slot(applicant, token)
    year = slot["years"][0]
    upload(applicant, token, slot["id"], pdf(f"noa {year}"))
    upload(applicant, token, slot["id"], pdf(f"reassessment {year}"))
    with env["factory"]() as db:
        application_id = services.application_by_token(db, token).id
    caseworker = new_client(env)
    login(caseworker)
    detail = caseworker.get(f"/api/caseworker/applications/{application_id}").json()
    assert detail["members"][0]["slots"][0]["reassessment_pair"] is True


# ---------------------------------------------------------------------------
# Background thorough check
# ---------------------------------------------------------------------------


def test_worker_runs_the_thorough_check_and_agreement_is_shown(env, tmp_path):
    env["settings"].thorough_backend = "fake"
    applicant = new_client(env)
    token = create_application(applicant, env["agencies"]["ON"])
    slot = first_slot(applicant, token)
    upload(applicant, token, slot["id"], pdf(f"noa {slot['years'][0]}"))

    with env["factory"]() as db:
        assert worker.run_once(db, FakeVerifier(), env["settings"].storage_dir) is True
        assert worker.run_once(db, FakeVerifier(), env["settings"].storage_dir) is False
        document = db.scalar(select(models.Document))
        assert services.agreement(document) == {
            "available": True,
            "agree": True,
            "class_agrees": True,
            "year_agrees": True,
        }


def test_timestamps_carry_their_utc_offset(env):
    client = new_client(env)
    token = create_application(client, env["agencies"]["ON"])
    slot = first_slot(client, token)
    upload(client, token, slot["id"], pdf("noa 2019"))
    uploaded_at = first_slot(client, token)["document"]["uploaded_at"]
    assert uploaded_at.endswith("+00:00")
