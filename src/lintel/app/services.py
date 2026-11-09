"""
Business logic for the portal, kept out of the web layer so it can be tested directly.

The parts worth reading closely (Walkthrough):
  - application_date_now(): the server sets the date, in Pacific time (decision 29).
  - needs_noa(): who provides NOAs (every member 18+ who isn't a full-time student).
  - The slots: A and B, an NOA each, required and checked; P and I optional and not checked.
  - upload_document(): store -> fast check -> agency policy -> warn or block -> replace -> audit.
  - apply_agency_policy(): an agency that doesn't accept reassessments treats them as "not an NOA".
  - effective_verdict(): a caseworker's override beats the automatic check.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from lintel.app import models
from lintel.app.messages import CASEWORKER_LABELS, applicant_message
from lintel.app.security import hash_token, new_link_token
from lintel.app.storage import store_files
from lintel.verification.contract import (
    NOA_CLASSES,
    CheckResult,
    DocumentClass,
    Issue,
    Verifier,
    applicant_issues,
)
from lintel.verification.decide import decide_issues, verify_document
from lintel.verification.year_rule import SlotRequirement, required_slots

PACIFIC = ZoneInfo("America/Vancouver")
ADULT_AGE = 18


class NotFound(LookupError):
    """The thing doesn't exist, or this user isn't allowed to know it exists."""


class InvalidRequest(ValueError):
    """The request breaks a rule (e.g. an override without a note)."""


# ---------------------------------------------------------------------------
# Dates and who needs NOAs
# ---------------------------------------------------------------------------


def application_date_now(now_utc: datetime | None = None) -> date:
    """Today's date in Pacific time. 8 pm on May 31 in Vancouver is still May 31 (not UTC's
    June 1), which matters for the early-year window."""
    now_utc = now_utc or datetime.now(UTC)
    return now_utc.astimezone(PACIFIC).date()


def age_on(date_of_birth: date, on: date) -> int:
    had_birthday = (on.month, on.day) >= (date_of_birth.month, date_of_birth.day)
    return on.year - date_of_birth.year - (0 if had_birthday else 1)


def needs_noa(member: models.HouseholdMember, application_date: date) -> bool:
    """Every member 18 or older who is not a full-time student (Feature Spec, Business rules).

    A declared student counts as a student unless a caseworker has marked it not verified."""
    is_adult = age_on(member.date_of_birth, application_date) >= ADULT_AGE
    is_student = member.full_time_student and member.student_verified is not False
    return is_adult and not is_student


def slot_requirements(application: models.Application) -> dict[str, SlotRequirement]:
    """Slot A and B requirements from the application date and the agency's settings."""
    settings = application.agency.settings
    slots = required_slots(
        application.application_date,
        early_window_enabled=settings.early_window_enabled,
        cutoff_month=settings.cutoff_month,
        cutoff_day=settings.cutoff_day,
    )
    return {slot.slot: slot for slot in slots}


def years_for_slot(requirement: SlotRequirement) -> list[int]:
    """Preferred year first, then any others: [2025, 2023]."""
    others = sorted(requirement.accepted_years - {requirement.preferred_year}, reverse=True)
    return [requirement.preferred_year, *others]


# ---------------------------------------------------------------------------
# The slots each adult who needs NOAs gets
# ---------------------------------------------------------------------------

# Required and checked: a Notice of Assessment for a tax year each.
NOA_SLOTS = ("A", "B")
# Optional, and kept as uploaded, with no automatic check (decision 78): the applicant may add
# them, a caseworker looks at them. The batch puts a document here only when it recognises it.
OPTIONAL_SLOTS = {
    "P": "Proof of Income Statement",
    "I": "ID or status document",
}
SLOT_ORDER = (*NOA_SLOTS, *OPTIONAL_SLOTS)  # how slots are listed: A, B, P, I


def is_checked(slot: models.DocumentSlot) -> bool:
    """Only the NOA slots are checked; anything uploaded to an optional slot is kept as it is."""
    return slot.slot in NOA_SLOTS


def ordered_slots(member: models.HouseholdMember) -> list[models.DocumentSlot]:
    return sorted(member.slots, key=lambda slot: SLOT_ORDER.index(slot.slot))


def slot_years(slot: models.DocumentSlot, requirements: dict[str, SlotRequirement]) -> list[int]:
    """The tax years an NOA slot asks for, preferred first; none for an optional slot."""
    return years_for_slot(requirements[slot.slot]) if is_checked(slot) else []


def slot_fields(slot: models.DocumentSlot, requirements: dict[str, SlotRequirement]) -> dict:
    """What both the applicant's and the caseworker's views say about a slot."""
    return {
        "id": slot.id,
        "slot": slot.slot,
        "label": OPTIONAL_SLOTS.get(slot.slot, "Notice of Assessment"),
        "required": is_checked(slot),
        "years": slot_years(slot, requirements),
    }


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------


def audit(
    db: Session,
    *,
    agency_id: int,
    application_id: int | None,
    actor: str,
    action: str,
    target_type: str,
    target_id: int,
    before: dict | None = None,
    after: dict | None = None,
) -> None:
    db.add(
        models.AuditLog(
            agency_id=agency_id,
            application_id=application_id,
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            before=before,
            after=after,
        )
    )


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------


@dataclass
class MemberInput:
    full_name: str
    date_of_birth: date
    full_time_student: bool = False


def create_application(
    db: Session, agency_id: int, contact_name: str, members: list[MemberInput]
) -> tuple[models.Application, str]:
    """
    Create an application with its household. Returns (application, private link token).

    The application date comes from the server clock, never from the request.
    """
    agency = db.get(models.Agency, agency_id)
    if agency is None:
        raise NotFound("agency")
    if not members:
        raise InvalidRequest("Add at least one household member.")

    token = new_link_token()
    created_at = datetime.now(UTC)
    application = models.Application(
        agency_id=agency.id,
        created_at=created_at,
        application_date=application_date_now(created_at),
        contact_name=contact_name.strip(),
        link_token_hash=hash_token(token),
    )
    db.add(application)
    db.flush()  # assigns application.id

    for member_input in members:
        member = models.HouseholdMember(
            application_id=application.id,
            full_name=member_input.full_name.strip(),
            date_of_birth=member_input.date_of_birth,
            full_time_student=member_input.full_time_student,
        )
        db.add(member)
        db.flush()
        if needs_noa(member, application.application_date):
            db.add_all([models.DocumentSlot(member_id=member.id, slot=s) for s in SLOT_ORDER])

    audit(
        db,
        agency_id=agency.id,
        application_id=application.id,
        actor="applicant",
        action="application_created",
        target_type="application",
        target_id=application.id,
        after={
            "application_date": application.application_date.isoformat(),
            "members": len(members),
        },
    )
    db.commit()
    return application, token


def application_by_token(db: Session, token: str) -> models.Application:
    application = db.scalar(
        select(models.Application).where(models.Application.link_token_hash == hash_token(token))
    )
    if application is None:
        raise NotFound("application")
    return application


def find_slot(application: models.Application, slot_id: int) -> models.DocumentSlot:
    for member in application.members:
        for slot in member.slots:
            if slot.id == slot_id:
                return slot
    raise NotFound("slot")


def current_document(slot: models.DocumentSlot) -> models.Document | None:
    for document in reversed(slot.documents):
        if document.status == "current":
            return document
    return None


# ---------------------------------------------------------------------------
# Uploads and checks
# ---------------------------------------------------------------------------


def apply_agency_policy(result: CheckResult, settings: models.AgencySettings) -> CheckResult:
    """An agency can narrow the valid classes (e.g. no reassessments). A class it doesn't accept
    is treated as "not an NOA" for that agency."""
    valid = set(settings.valid_classes or [])
    if result.document_class in NOA_CLASSES and result.document_class.value not in valid:
        result.issues = [Issue.NOT_NOA]
        result.year_ok = None
    return result


@dataclass
class UploadOutcome:
    document: models.Document
    result: CheckResult | None  # None for an optional slot: not checked
    status: str  # "ok", "warning" or "blocked"
    messages: list[str]


def applicant_messages(result: CheckResult, required_years: list[int]) -> list[str]:
    return [
        applicant_message(issue, required_years, result.tax_year, result.looks_like)
        for issue in applicant_issues(result)
    ]


def upload_document(
    db: Session,
    application: models.Application,
    slot: models.DocumentSlot,
    contents: list[bytes],
    verifier: Verifier,
    storage_dir: Path,
    max_bytes: int,
    max_files: int,
    queue_thorough: bool,
) -> UploadOutcome:
    """
    The applicant's upload, end to end:
      1. store the files safely (type checked from content, random names),
      2. run the fast check on them (verify_document: rules, timing, crash-safe),
      3. apply the agency's policy (valid classes),
      4. warn (default) or block (agency setting) if the applicant should see a warning,
      5. a new current document replaces the old one, which is kept and logged,
      6. queue the thorough check, if one is configured,
      7. write the audit trail.
    An optional slot (P or I) skips 2, 3, 4 and 6: what's uploaded there is kept as it is.
    """
    if not is_checked(slot):
        return _keep_unchecked(db, application, slot, contents, storage_dir, max_bytes, max_files)

    settings = application.agency.settings
    requirement = slot_requirements(application)[slot.slot]
    required_years = years_for_slot(requirement)

    document = models.Document(slot_id=slot.id, status="pending")
    db.add(document)
    db.flush()
    stored = _store(db, application, document, contents, storage_dir, max_bytes, max_files)

    result = verify_document(verifier, [item.path for item in stored], requirement.accepted_years)
    result = apply_agency_policy(result, settings)
    warned = bool(applicant_issues(result))
    db.add(
        models.CheckRecord(
            document_id=document.id,
            tier="fast",
            backend=result.backend,
            result=result.model_dump(mode="json"),
            applicant_warned=warned,
        )
    )

    if warned and settings.block_on_fail:
        status = "blocked"
        document.status = "blocked"
    else:
        status = "warning" if warned else "ok"
        _make_current(db, application, slot, document)

    if queue_thorough and document.status == "current":
        db.add(models.Job(document_id=document.id, tier="thorough"))

    audit(
        db,
        agency_id=application.agency_id,
        application_id=application.id,
        actor="applicant",
        action="document_uploaded",
        target_type="document",
        target_id=document.id,
        after={"slot": slot.slot, "files": len(stored), "status": document.status},
    )
    audit(
        db,
        agency_id=application.agency_id,
        application_id=application.id,
        actor="system",
        action="verdict_fast",
        target_type="document",
        target_id=document.id,
        after=verdict_summary(result),
    )
    db.commit()

    return UploadOutcome(document, result, status, applicant_messages(result, required_years))


def _store(db, application, document, contents, storage_dir, max_bytes, max_files):
    """Store an upload's files under the document's folder, one DocumentFile row each."""
    folder = storage_dir / str(application.agency_id) / str(application.id) / str(document.id)
    stored = store_files(contents, folder, max_bytes=max_bytes, max_files=max_files)
    for order, item in enumerate(stored, start=1):
        db.add(
            models.DocumentFile(
                document_id=document.id,
                page_order=order,
                stored_name=item.stored_name,
                content_type=item.content_type,
                size_bytes=item.size_bytes,
            )
        )
    return stored


def _make_current(db, application, slot, document) -> None:
    """The new document becomes the slot's current one; the old one is kept, marked replaced."""
    previous = current_document(slot)
    if previous is not None:
        previous.status = "replaced"
        previous.replaced_at = datetime.now(UTC)
        audit(
            db,
            agency_id=application.agency_id,
            application_id=application.id,
            actor="applicant",
            action="document_replaced",
            target_type="document",
            target_id=previous.id,
            after={"replaced_by": document.id},
        )
    document.status = "current"


def _keep_unchecked(
    db, application, slot, contents, storage_dir, max_bytes, max_files
) -> UploadOutcome:
    """An optional slot's upload: stored safely and made current like any other, never checked,
    so no warning and no verdict. The audit row says it wasn't checked."""
    document = models.Document(slot_id=slot.id, status="pending")
    db.add(document)
    db.flush()
    stored = _store(db, application, document, contents, storage_dir, max_bytes, max_files)
    _make_current(db, application, slot, document)
    audit(
        db,
        agency_id=application.agency_id,
        application_id=application.id,
        actor="applicant",
        action="document_uploaded",
        target_type="document",
        target_id=document.id,
        after={
            "slot": slot.slot,
            "files": len(stored),
            "status": document.status,
            "checked": False,
        },
    )
    db.commit()
    return UploadOutcome(document, None, "ok", [])


def verdict_summary(result: CheckResult) -> dict:
    return {
        "backend": result.backend,
        "document_class": result.document_class.value if result.document_class else None,
        "tax_year": result.tax_year,
        "issues": [issue.value for issue in result.issues],
        "latency_ms": result.latency_ms,
    }


def run_thorough_check(db: Session, job: models.Job, verifier: Verifier, storage_dir: Path) -> None:
    """The background check for one job (the worker calls this)."""
    document = db.get(models.Document, job.document_id)
    slot = document.slot
    application = slot.member.application
    requirement = slot_requirements(application)[slot.slot]
    folder = storage_dir / str(application.agency_id) / str(application.id) / str(document.id)
    files = [folder / f.stored_name for f in document.files]

    result = verify_document(verifier, files, requirement.accepted_years)
    result = apply_agency_policy(result, application.agency.settings)
    db.add(
        models.CheckRecord(
            document_id=document.id,
            tier="thorough",
            backend=result.backend,
            result=result.model_dump(mode="json"),
            applicant_warned=bool(applicant_issues(result)),
        )
    )
    audit(
        db,
        agency_id=application.agency_id,
        application_id=application.id,
        actor="system",
        action="verdict_thorough",
        target_type="document",
        target_id=document.id,
        after=verdict_summary(result),
    )


# ---------------------------------------------------------------------------
# Caseworker actions
# ---------------------------------------------------------------------------


def caseworker_application(
    db: Session, caseworker: models.Caseworker, application_id: int
) -> models.Application:
    """Agency isolation (guardrail 8): another agency's application is simply "not found"."""
    application = db.get(models.Application, application_id)
    if application is None or application.agency_id != caseworker.agency_id:
        raise NotFound("application")
    return application


def caseworker_slot(
    db: Session, caseworker: models.Caseworker, slot_id: int
) -> models.DocumentSlot:
    slot = db.get(models.DocumentSlot, slot_id)
    if slot is None or slot.member.application.agency_id != caseworker.agency_id:
        raise NotFound("slot")
    return slot


def caseworker_document(
    db: Session, caseworker: models.Caseworker, document_id: int
) -> models.Document:
    document = db.get(models.Document, document_id)
    if document is None or document.slot.member.application.agency_id != caseworker.agency_id:
        raise NotFound("document")
    return document


def record_caseworker_download(
    db: Session,
    caseworker: models.Caseworker,
    application: models.Application,
    target_type: str,
    target_id: int,
    details: dict,
) -> None:
    """A caseworker opened or downloaded a document: one audit row each time (decision 68)."""
    audit(
        db,
        agency_id=application.agency_id,
        application_id=application.id,
        actor=f"caseworker:{caseworker.id}",
        action="caseworker_download",
        target_type=target_type,
        target_id=target_id,
        after=details,
    )
    db.commit()


def override_document(
    db: Session, caseworker: models.Caseworker, document_id: int, decision: str, note: str
) -> models.Override:
    if decision not in ("accept", "reject"):
        raise InvalidRequest("The decision must be accept or reject.")
    note = (note or "").strip()
    if len(note) < 5:
        raise InvalidRequest("A note explaining the decision is required.")

    document = caseworker_document(db, caseworker, document_id)
    application = document.slot.member.application
    before = effective_verdict(document)
    override = models.Override(
        document_id=document.id, caseworker_id=caseworker.id, decision=decision, note=note
    )
    db.add(override)
    audit(
        db,
        agency_id=application.agency_id,
        application_id=application.id,
        actor=f"caseworker:{caseworker.id}",
        action="override",
        target_type="document",
        target_id=document.id,
        before={"verdict": before},
        after={"verdict": "accepted" if decision == "accept" else "rejected", "note": note},
    )
    db.commit()
    return override


def change_application_date(
    db: Session, caseworker: models.Caseworker, application_id: int, new_date: date, note: str
) -> models.Application:
    """Only caseworkers can change the date (decision 29), with a note, audited (decision 30)."""
    note = (note or "").strip()
    if len(note) < 5:
        raise InvalidRequest("A note explaining the change is required.")
    application = caseworker_application(db, caseworker, application_id)
    old = application.application_date
    application.application_date = new_date
    audit(
        db,
        agency_id=application.agency_id,
        application_id=application.id,
        actor=f"caseworker:{caseworker.id}",
        action="application_date_changed",
        target_type="application",
        target_id=application.id,
        before={"application_date": old.isoformat()},
        after={"application_date": new_date.isoformat(), "note": note},
    )
    db.commit()
    return application


# ---------------------------------------------------------------------------
# What the caseworker sees
# ---------------------------------------------------------------------------


def latest_check(document: models.Document, tier: str) -> CheckResult | None:
    for record in reversed(document.checks):
        if record.tier == tier:
            return CheckResult(**record.result)
    return None


def effective_verdict(document: models.Document) -> str:
    """accepted / rejected (a caseworker decided), or passed / flagged (automatic only), or
    not_checked for a document in an optional slot nobody has decided on yet."""
    if document.overrides:
        return "accepted" if document.overrides[-1].decision == "accept" else "rejected"
    if not is_checked(document.slot):
        return "not_checked"
    fast = latest_check(document, "fast")
    if fast is None:
        return "pending"
    return "flagged" if applicant_issues(fast) or fast.issues else "passed"


def agreement(document: models.Document) -> dict:
    """
    The honest confidence signal (Build Plan finding 9): do independent checks agree?
    Compares the fast and thorough results on type and year when both exist.
    """
    fast = latest_check(document, "fast")
    thorough = latest_check(document, "thorough")
    if fast is None or thorough is None:
        return {"available": False}
    same_class = fast.document_class == thorough.document_class
    same_year = fast.tax_year == thorough.tax_year
    return {
        "available": True,
        "agree": same_class and same_year,
        "class_agrees": same_class,
        "year_agrees": same_year,
    }


def reassessment_pair(slot: models.DocumentSlot) -> bool:
    """An NOA and a reassessment for the same year in one slot: the reassessment is current and
    the pair is flagged (Feature Spec, Business rules)."""
    current = current_document(slot)
    if current is None:
        return False
    current_check = latest_check(current, "fast")
    if current_check is None or current_check.document_class != DocumentClass.REASSESSMENT:
        return False
    for document in slot.documents:
        if document.id == current.id:
            continue
        check = latest_check(document, "fast")
        if (
            check
            and check.document_class == DocumentClass.NOA
            and check.tax_year == current_check.tax_year
        ):
            return True
    return False


def describe_issues(result: CheckResult) -> list[dict]:
    return [
        {
            "code": issue.value,
            "label": CASEWORKER_LABELS.get(issue, issue.value),
            "applicant_visible": issue in applicant_issues(result),
        }
        for issue in result.issues
    ]


def rejudge(result: CheckResult, accepted_years) -> CheckResult:
    """Re-apply the judgment to stored observations (e.g. after a date change), no model run."""
    return decide_issues(result.model_copy(), accepted_years)
