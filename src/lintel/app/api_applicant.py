"""
The applicant's API. No login: the applicant's private link token is the key (decision row 34,
Proposed; a real portal would use accounts, Build Plan finding 20).

What the applicant sees is deliberately limited: their own slots, a plain-language warning per
problem, never the caseworker-only flags or the raw check details.
"""

import logging
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from lintel.app import batch as batches
from lintel.app import models, pdfs, services
from lintel.app.storage import UploadRejected

log = logging.getLogger(__name__)


class MemberIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    date_of_birth: date
    full_time_student: bool = False


class ApplicationIn(BaseModel):
    agency_id: int
    contact_name: str = Field(min_length=1, max_length=200)
    members: list[MemberIn] = Field(min_length=1, max_length=12)
    # Note: no application_date field. The server sets it (decision 29).


class AssignmentIn(BaseModel):
    document: int  # the document's index in the batch
    slot_id: int | None  # None: "don't use"


class BatchConfirmIn(BaseModel):
    assignments: list[AssignmentIn] = Field(max_length=100)


def build_router(get_db, get_state) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/agencies")
    def list_agencies(db: Session = Depends(get_db)):
        agencies = db.scalars(select(models.Agency).order_by(models.Agency.name)).all()
        return [{"id": a.id, "name": a.name, "province": a.province} for a in agencies]

    @router.post("/applications", status_code=201)
    def create_application(body: ApplicationIn, db: Session = Depends(get_db)):
        try:
            application, token = services.create_application(
                db,
                agency_id=body.agency_id,
                contact_name=body.contact_name,
                members=[services.MemberInput(**m.model_dump()) for m in body.members],
            )
        except services.NotFound:
            raise HTTPException(404, "Agency not found.") from None
        except services.InvalidRequest as exc:
            raise HTTPException(422, str(exc)) from None
        return {"token": token, "application_date": application.application_date.isoformat()}

    @router.get("/apply/{token}")
    def view_application(token: str, db: Session = Depends(get_db)):
        application = _application(db, token)
        requirements = services.slot_requirements(application)
        members = []
        for member in application.members:
            slots = []
            for slot in member.slots:
                years = services.years_for_slot(requirements[slot.slot])
                current = services.current_document(slot)
                slots.append(
                    {
                        "id": slot.id,
                        "slot": slot.slot,
                        "years": years,
                        "document": _applicant_document_view(current, years),
                    }
                )
            members.append(
                {
                    "id": member.id,
                    "full_name": member.full_name,
                    "needs_noa": bool(member.slots),
                    "slots": slots,
                }
            )
        return {
            "agency": application.agency.name,
            "contact_name": application.contact_name,
            "application_date": application.application_date.isoformat(),
            "members": members,
            # Batch upload is offered when exactly one adult needs an NOA (decision 62).
            "batch_available": sum(1 for member in members if member["needs_noa"]) == 1,
        }

    @router.post("/apply/{token}/slots/{slot_id}/upload")
    # A plain `def`, not `async def`: the check (OCR, maybe a model call) blocks for a second or
    # more, and FastAPI runs plain functions in a worker thread so other requests keep flowing.
    def upload(
        token: str,
        slot_id: int,
        request: Request,
        files: list[UploadFile] = File(...),
        db: Session = Depends(get_db),
    ):
        state = get_state(request)
        application = _application(db, token)
        try:
            slot = services.find_slot(application, slot_id)
        except services.NotFound:
            raise HTTPException(404, "Not found.") from None

        settings = state.settings
        max_bytes = settings.max_upload_mb * 1024 * 1024
        contents = []
        for upload_file in files[: settings.max_files_per_upload + 1]:
            # Read at most one byte over the limit, so a huge file is rejected without
            # reading all of it into memory.
            contents.append(upload_file.file.read(max_bytes + 1))

        try:
            outcome = services.upload_document(
                db,
                application,
                slot,
                contents,
                state.fast_verifier,
                settings.storage_dir,
                max_bytes=max_bytes,
                max_files=settings.max_files_per_upload,
                queue_thorough=bool(settings.thorough_backend),
            )
        except UploadRejected as exc:
            db.rollback()
            raise HTTPException(422, str(exc)) from None

        return {
            "status": outcome.status,
            "messages": outcome.messages,
            "detected_year": outcome.result.tax_year,
            "document_id": outcome.document.id,
        }

    @router.get("/apply/{token}/slots/{slot_id}/pdf")
    def slot_pdf(token: str, slot_id: int, request: Request, db: Session = Depends(get_db)):
        """The slot's documents as one PDF, to download (decision 68)."""
        application = _application(db, token)
        try:
            slot = services.find_slot(application, slot_id)
        except services.NotFound:
            raise HTTPException(404, "Not found.") from None
        data = pdfs.slot_pdf(slot, get_state(request).settings.storage_dir)
        if data is None:
            raise HTTPException(404, "Nothing uploaded yet.")
        disposition = f'attachment; filename="{pdfs.pdf_filename(slot)}"'
        return Response(
            data,
            media_type="application/pdf",
            headers={"Content-Disposition": disposition, "Cache-Control": "private, no-store"},
        )

    # --- Batch upload (decision 62) ---

    @router.post("/apply/{token}/batch")
    def batch_upload(
        token: str,
        request: Request,
        files: list[UploadFile] = File(...),
        db: Session = Depends(get_db),
    ):
        state = get_state(request)
        application = _application(db, token)
        settings = state.settings
        max_bytes = settings.max_upload_mb * 1024 * 1024
        chosen = files[: settings.max_files_per_batch + 1]
        contents = [upload_file.file.read(max_bytes + 1) for upload_file in chosen]
        try:
            batch = batches.create_batch(
                db,
                application,
                contents,
                [upload_file.filename or "" for upload_file in chosen],
                state.page_classifier,
                settings.storage_dir,
                max_bytes=max_bytes,
                max_files=settings.max_files_per_batch,
            )
        except (UploadRejected, services.InvalidRequest) as exc:
            db.rollback()
            raise HTTPException(422, str(exc)) from None
        except batches.BatchFailed as exc:
            # The reason goes to the server's log only (e.g. a 401 from the model server), so
            # whoever runs the app can see it; the applicant gets the plain message below.
            log.warning("Batch sort failed: %s", exc)
            db.rollback()
            raise HTTPException(
                503, "We couldn't sort your pages right now. Please upload to each slot instead."
            ) from None
        return batches.batch_view(batch, application)

    @router.get("/apply/{token}/batch/{batch_id}")
    def batch_get(token: str, batch_id: int, request: Request, db: Session = Depends(get_db)):
        application = _application(db, token)
        try:
            settings = get_state(request).settings
            batch = batches.get_batch(
                db, application, batch_id, settings.storage_dir, settings.batch_keep_days
            )
            return batches.batch_view(batch, application)
        except services.NotFound:
            raise HTTPException(404, "Not found.") from None

    @router.post("/apply/{token}/batch/{batch_id}/confirm")
    # Plain `def`: each confirmed document runs the fast check.
    def batch_confirm(
        token: str,
        batch_id: int,
        body: BatchConfirmIn,
        request: Request,
        db: Session = Depends(get_db),
    ):
        state = get_state(request)
        application = _application(db, token)
        settings = state.settings
        assignments = {item.document: item.slot_id for item in body.assignments}
        if len(assignments) != len(body.assignments):
            raise HTTPException(422, "Each document can only be listed once.")
        try:
            results = batches.confirm_batch(
                db,
                application,
                batch_id,
                assignments,
                state.fast_verifier,
                settings.storage_dir,
                max_bytes=settings.max_upload_mb * 1024 * 1024,
                max_files=settings.max_files_per_batch,
                queue_thorough=bool(settings.thorough_backend),
                keep_days=settings.batch_keep_days,
            )
        except services.NotFound:
            raise HTTPException(404, "Not found.") from None
        except (services.InvalidRequest, UploadRejected) as exc:
            db.rollback()
            raise HTTPException(422, str(exc)) from None
        return {"results": results}

    @router.get("/apply/{token}/batch/{batch_id}/pages/{page_index}/thumbnail")
    def batch_thumbnail(
        token: str, batch_id: int, page_index: int, request: Request, db: Session = Depends(get_db)
    ):
        application = _application(db, token)
        settings = get_state(request).settings
        try:
            batch = batches.get_batch(
                db, application, batch_id, settings.storage_dir, settings.batch_keep_days
            )
            jpeg = batches.page_thumbnail(batch, application, settings.storage_dir, page_index)
        except services.NotFound:
            raise HTTPException(404, "Not found.") from None
        return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": "private"})

    return router


def _application(db: Session, token: str) -> models.Application:
    try:
        return services.application_by_token(db, token)
    except services.NotFound:
        raise HTTPException(404, "This link isn't valid.") from None


def _applicant_document_view(document: models.Document | None, years: list[int]) -> dict | None:
    if document is None:
        return None
    fast = services.latest_check(document, "fast")
    messages = services.applicant_messages(fast, years) if fast else []
    return {
        "uploaded_at": models.iso_utc(document.uploaded_at),
        "files": len(document.files),
        "status": "warning" if messages else "ok",
        "messages": messages,
    }
