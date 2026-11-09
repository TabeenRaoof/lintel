"""
The caseworker's API. Login with a username and password (argon2-hashed); the session lives in a
signed, HTTP-only cookie.

Every query goes through services.caseworker_application / caseworker_document, which return
"not found" for another agency's data (guardrail 8), so the existence of another agency's
applications is never revealed.

CSRF note: state-changing caseworker requests accept JSON only and the cookie is SameSite=Lax, so
a form on another site can't submit them.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from lintel.app import models, pdfs, services
from lintel.app.security import verify_password


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class OverrideIn(BaseModel):
    decision: str
    note: str = Field(max_length=2000)


class DateChangeIn(BaseModel):
    application_date: date
    note: str = Field(max_length=2000)


def build_router(get_db, get_state) -> APIRouter:
    router = APIRouter(prefix="/api")

    def current_caseworker(request: Request, db: Session = Depends(get_db)) -> models.Caseworker:
        caseworker_id = request.session.get("caseworker_id")
        caseworker = db.get(models.Caseworker, caseworker_id) if caseworker_id else None
        if caseworker is None:
            raise HTTPException(401, "Please log in.")
        return caseworker

    # --- Login ---

    @router.post("/auth/login")
    def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
        caseworker = db.scalar(
            select(models.Caseworker).where(models.Caseworker.username == body.username)
        )
        # Same message whether the username or the password was wrong.
        if caseworker is None or not verify_password(caseworker.password_hash, body.password):
            raise HTTPException(401, "Invalid username or password.")
        request.session.clear()
        request.session["caseworker_id"] = caseworker.id
        return _me(caseworker)

    @router.post("/auth/logout")
    def logout(request: Request):
        request.session.clear()
        return {"ok": True}

    @router.get("/auth/me")
    def me(caseworker: models.Caseworker = Depends(current_caseworker)):
        return _me(caseworker)

    # --- Queue ---

    @router.get("/caseworker/applications")
    def queue(
        caseworker: models.Caseworker = Depends(current_caseworker), db: Session = Depends(get_db)
    ):
        applications = db.scalars(
            select(models.Application)
            .where(models.Application.agency_id == caseworker.agency_id)  # isolation
            .order_by(models.Application.application_date, models.Application.created_at)
        ).all()
        rows = []
        for application in applications:
            # The required slots only: an optional slot left empty doesn't hold anything up.
            slots = [
                slot
                for member in application.members
                for slot in member.slots
                if services.is_checked(slot)
            ]
            current = [services.current_document(slot) for slot in slots]
            uploaded = [doc for doc in current if doc is not None]
            verdicts = [services.effective_verdict(doc) for doc in uploaded]
            rows.append(
                {
                    "id": application.id,
                    "contact_name": application.contact_name,
                    "application_date": application.application_date.isoformat(),
                    "slots_needed": len(slots),
                    "slots_uploaded": len(uploaded),
                    "flagged": verdicts.count("flagged"),
                    "rejected": verdicts.count("rejected"),
                }
            )
        return rows

    # --- One application ---

    @router.get("/caseworker/applications/{application_id}")
    def detail(
        application_id: int,
        caseworker: models.Caseworker = Depends(current_caseworker),
        db: Session = Depends(get_db),
    ):
        application = _get(services.caseworker_application, db, caseworker, application_id)
        requirements = services.slot_requirements(application)
        members = []
        for member in application.members:
            slots = []
            for slot in services.ordered_slots(member):
                current = services.current_document(slot)
                history = [d for d in slot.documents if current is None or d.id != current.id]
                slots.append(
                    {
                        **services.slot_fields(slot, requirements),
                        "current": _document_view(current) if current else None,
                        "reassessment_pair": services.reassessment_pair(slot),
                        "history": [_document_view(d) for d in reversed(history)],
                    }
                )
            members.append(
                {
                    "id": member.id,
                    "full_name": member.full_name,
                    "date_of_birth": member.date_of_birth.isoformat(),
                    "full_time_student": member.full_time_student,
                    "needs_noa": services.needs_noa(member, application.application_date),
                    "slots": slots,
                }
            )
        audit_rows = db.scalars(
            select(models.AuditLog)
            .where(models.AuditLog.application_id == application.id)
            .where(models.AuditLog.agency_id == caseworker.agency_id)
            .order_by(models.AuditLog.id.desc())
        ).all()
        return {
            "id": application.id,
            "contact_name": application.contact_name,
            "application_date": application.application_date.isoformat(),
            "created_at": models.iso_utc(application.created_at),
            "members": members,
            "audit": [
                {
                    "at": models.iso_utc(row.created_at),
                    "actor": row.actor,
                    "action": row.action,
                    "target": f"{row.target_type} {row.target_id}",
                    "before": row.before,
                    "after": row.after,
                }
                for row in audit_rows
            ],
        }

    @router.post("/caseworker/documents/{document_id}/override")
    def override(
        document_id: int,
        body: OverrideIn,
        caseworker: models.Caseworker = Depends(current_caseworker),
        db: Session = Depends(get_db),
    ):
        try:
            services.override_document(db, caseworker, document_id, body.decision, body.note)
        except services.NotFound:
            raise HTTPException(404, "Not found.") from None
        except services.InvalidRequest as exc:
            raise HTTPException(422, str(exc)) from None
        return {"ok": True}

    @router.post("/caseworker/applications/{application_id}/application-date")
    def change_date(
        application_id: int,
        body: DateChangeIn,
        caseworker: models.Caseworker = Depends(current_caseworker),
        db: Session = Depends(get_db),
    ):
        try:
            application = services.change_application_date(
                db, caseworker, application_id, body.application_date, body.note
            )
        except services.NotFound:
            raise HTTPException(404, "Not found.") from None
        except services.InvalidRequest as exc:
            raise HTTPException(422, str(exc)) from None
        return {"application_date": application.application_date.isoformat()}

    @router.get("/caseworker/slots/{slot_id}/pdf")
    def slot_pdf(
        slot_id: int,
        request: Request,
        caseworker: models.Caseworker = Depends(current_caseworker),
        db: Session = Depends(get_db),
    ):
        """The slot's documents as one PDF, opened in the browser (decision 68)."""
        slot = _get(services.caseworker_slot, db, caseworker, slot_id)
        data = pdfs.slot_pdf(slot, get_state(request).settings.storage_dir)
        if data is None:
            raise HTTPException(404, "Nothing uploaded yet.")
        documents = [document.id for document in pdfs.slot_notices(slot)]
        services.record_caseworker_download(
            db, caseworker, slot.member.application, "slot", slot.id, {"documents": documents}
        )
        disposition = f'inline; filename="{pdfs.pdf_filename(slot)}"'
        return Response(
            data,
            media_type="application/pdf",
            headers={"Content-Disposition": disposition, "Cache-Control": "private, no-store"},
        )

    @router.get("/caseworker/documents/{document_id}/files/{file_id}")
    def download(
        document_id: int,
        file_id: int,
        request: Request,
        caseworker: models.Caseworker = Depends(current_caseworker),
        db: Session = Depends(get_db),
    ):
        document = _get(services.caseworker_document, db, caseworker, document_id)
        stored = next((f for f in document.files if f.id == file_id), None)
        if stored is None:
            raise HTTPException(404, "Not found.")
        application = document.slot.member.application
        path = (
            get_state(request).settings.storage_dir
            / str(application.agency_id)
            / str(application.id)
            / str(document.id)
            / stored.stored_name
        )
        services.record_caseworker_download(
            db, caseworker, application, "document", document.id, {"file_id": stored.id}
        )
        return FileResponse(path, media_type=stored.content_type)

    return router


def _get(finder, db, caseworker, object_id):
    try:
        return finder(db, caseworker, object_id)
    except services.NotFound:
        raise HTTPException(404, "Not found.") from None


def _me(caseworker: models.Caseworker) -> dict:
    return {
        "id": caseworker.id,
        "username": caseworker.username,
        "display_name": caseworker.display_name,
        "agency": caseworker.agency.name,
    }


def _document_view(document: models.Document) -> dict:
    fast = services.latest_check(document, "fast")
    thorough = services.latest_check(document, "thorough")
    return {
        "id": document.id,
        "status": document.status,
        "uploaded_at": models.iso_utc(document.uploaded_at),
        "verdict": services.effective_verdict(document),
        "files": [
            {"id": f.id, "page_order": f.page_order, "content_type": f.content_type}
            for f in document.files
        ],
        "fast": _check_view(fast),
        "thorough": _check_view(thorough),
        "agreement": services.agreement(document),
        "overrides": [
            {
                "decision": o.decision,
                "note": o.note,
                "by": o.caseworker.display_name,
                "at": models.iso_utc(o.created_at),
            }
            for o in document.overrides
        ],
    }


def _check_view(result) -> dict | None:
    if result is None:
        return None
    return {
        "backend": result.backend,
        "source": result.source.value if result.source else None,
        "document_class": result.document_class.value if result.document_class else None,
        "looks_like": result.looks_like,
        "tax_year": result.tax_year,
        "year_ok": result.year_ok,
        "complete": result.complete,
        "readable": result.readable,
        "noa_pages": result.noa_pages,
        "page_count": result.page_count,
        "issues": services.describe_issues(result),
        "model_self_report": result.model_self_report,  # labelled uncalibrated in the UI
        "latency_ms": result.latency_ms,
        "error": result.error,
    }
