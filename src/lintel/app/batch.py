"""
Batch upload for one adult (decision 62).

  1. create_batch(): store the files (same safety rules as any upload), label every page (the
     page classifier), group the pages into documents (grouping.py) and propose a slot for each
     document (propose_slot). Grouping and proposals are plain code. Nothing goes into a slot yet.
  2. The applicant sees the documents in a table sorted by slot, and confirms or corrects where
     each one goes (or leaves it out).
  3. confirm_batch(): every document the applicant put in a slot goes through upload_document(),
     the same path as a single upload: the same check, warnings, audit trail and caseworker view.
     The page labels only ever propose; they never accept anything.

What a batch keeps (decision 66):
  - At confirmation the batch's own files are deleted. The documents put in a slot were copied
    there by upload_document(); the ones marked "Don't use" are gone, with an audit row only.
  - A batch nobody confirms is deleted after 7 days (Settings.batch_keep_days): when the app
    starts, every hour while it runs, and whenever the applicant opens it again.
  In both cases the batch row keeps only its outline (status, dates, classifier): the file
  names, page labels and document list are cleared.

The parts worth reading closely (Walkthrough): propose_slot() and confirm_batch().
"""

import io
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pymupdf
from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from lintel.app import models, services
from lintel.app.services import InvalidRequest, NotFound
from lintel.app.storage import UploadRejected, store_files
from lintel.verification.grouping import GroupedDocument, group_pages
from lintel.verification.pages import MODEL_NOT_NOA, BatchFile, PageType, TooManyPages

THUMBNAIL_SIDE = 320


class BatchFailed(RuntimeError):
    """The page classifier couldn't run (e.g. the model server is down): our failure."""


@dataclass
class SlotOption:
    slot_id: int
    slot: str  # "A" or "B"
    years: list[int]  # the preferred year first


# ---------------------------------------------------------------------------
# Proposing a slot for each document
# ---------------------------------------------------------------------------


def propose_slot(document: GroupedDocument, options: list[SlotOption]) -> tuple[int | None, str]:
    """
    (slot id or None, reason). Only a readable NOA or reassessment with a tax year gets a slot:
      1. the slot whose preferred year is the document's year,
      2. else a slot that also accepts that year (the early-year window),
      3. else none: "wrong_year".
    Two documents may get the same slot (an NOA and its reassessment): both are uploaded, the
    reassessment last, and the existing rule flags the pair for the caseworker.
    """
    if not document.readable:
        return None, "unreadable"
    if not document.is_noa:
        return None, "not_noa"
    year = document.tax_year
    if year is None:
        return None, "year_not_found"
    for option in options:
        if option.years[0] == year:
            return option.slot_id, "matches"
    for option in options:
        if year in option.years:
            return option.slot_id, "matches"
    return None, "wrong_year"


TYPE_LABELS = {
    PageType.NOA: "Notice of Assessment",
    PageType.REASSESSMENT: "Notice of Reassessment",
    PageType.OTHER_CRA: "Another CRA document",
    PageType.HOUSING_LETTER: "Letter from a housing office",
    PageType.PAY_STUB: "Pay stub",
    PageType.OTHER: "Other document",
}


def describe(document: dict, options: list[SlotOption]) -> tuple[str, str | None]:
    """The table's "What we found" and the note under it, for one stored document."""
    years = sorted({year for option in options for year in option.years})
    years_text = " and ".join(str(year) for year in years)
    reason = document["reason"]
    if reason == "unreadable":
        return "Couldn't read this page", "Take a clearer photo, or choose where it goes."
    label = TYPE_LABELS[PageType(document["doc_type"])]
    if document["looks_like"] and document["doc_type"] not in ("noa", "reassessment"):
        label = document["looks_like"][:1].upper() + document["looks_like"][1:]
    # No year after the model's "Not a Notice of Assessment": it reads as "not the 2024 NOA".
    if document["tax_year"] is not None and document["looks_like"] != MODEL_NOT_NOA:
        label = f"{label}, tax year {document['tax_year']}"
    notes = {
        "matches": None,
        # The row is also tagged "Not part of this application" (BatchUpload.tsx).
        "not_noa": 'Set to "Don\'t use". If it is a Notice of Assessment, choose its slot.',
        "year_not_found": "We couldn't read the tax year. Choose the year it's for.",
        "wrong_year": f"This application needs tax years {years_text}.",
    }
    return label, notes[reason]


def slot_options(member: models.HouseholdMember, application: models.Application):
    requirements = services.slot_requirements(application)
    return [
        SlotOption(slot.id, slot.slot, services.years_for_slot(requirements[slot.slot]))
        for slot in member.slots
    ]


# ---------------------------------------------------------------------------
# 1. Upload, label, group, propose
# ---------------------------------------------------------------------------


def single_adult(application: models.Application) -> models.HouseholdMember:
    """Batch upload is for one adult only (decision 58)."""
    adults = [member for member in application.members if member.slots]
    if len(adults) != 1:
        raise InvalidRequest(
            "Uploading everything at once works when one adult needs an NOA. "
            "Please upload to each person's slots instead."
        )
    return adults[0]


def create_batch(
    db: Session,
    application: models.Application,
    contents: list[bytes],
    names: list[str],
    classifier,
    storage_dir: Path,
    max_bytes: int,
    max_files: int,
) -> models.UploadBatch:
    member = single_adult(application)
    batch = models.UploadBatch(
        application_id=application.id,
        member_id=member.id,
        classifier=classifier.name,
        files=[],
        pages=[],
        documents=[],
    )
    db.add(batch)
    db.flush()

    folder = batch_folder(batch, application, storage_dir)
    stored = store_files(contents, folder, max_bytes=max_bytes, max_files=max_files)
    files = [BatchFile(item.path, item.content_type == "application/pdf") for item in stored]

    try:
        pages = classifier.classify(files)
    except (TooManyPages, ValueError) as exc:  # too many pages, a password-protected PDF
        raise UploadRejected(str(exc)) from exc
    except Exception as exc:
        raise BatchFailed(f"{type(exc).__name__}: {exc}") from exc

    grouped = group_pages(pages, files)
    options = slot_options(member, application)
    documents = []
    for document in grouped:
        slot_id, reason = propose_slot(document, options)
        documents.append(
            {
                "pages": [pages.index(page) for page in document.pages],
                "doc_type": document.doc_type.value,
                "tax_year": document.tax_year,
                "readable": document.readable,
                "looks_like": document.looks_like,
                "proposed_slot_id": slot_id,
                "reason": reason,
            }
        )

    batch.files = [
        {
            "stored_name": item.stored_name,
            "content_type": item.content_type,
            "size_bytes": item.size_bytes,
            "name": (name or "file")[:120],  # shown in the table only, never used in a path
            "pages": sum(1 for page in pages if page.file_index == index),
        }
        for index, (item, name) in enumerate(zip(stored, names, strict=True))
    ]
    batch.pages = [page.model_dump(mode="json") for page in pages]
    batch.documents = documents
    services.audit(
        db,
        agency_id=application.agency_id,
        application_id=application.id,
        actor="applicant",
        action="batch_uploaded",
        target_type="upload_batch",
        target_id=batch.id,
        after={
            "files": len(stored),
            "pages": len(pages),
            "documents": len(documents),
            "classifier": classifier.name,
        },
    )
    db.commit()
    return batch


def batch_view(batch: models.UploadBatch, application: models.Application) -> dict:
    """The proposal as the applicant's table shows it, sorted: by slot, then the NOAs with no
    slot yet, then everything else; by tax year within each."""
    member = next(m for m in application.members if m.id == batch.member_id)
    options = slot_options(member, application)
    slot_order = {option.slot_id: n for n, option in enumerate(options)}

    rows = []
    for index, document in enumerate(batch.documents):
        label, note = describe(document, options)
        slot_id = document["proposed_slot_id"]
        group = (
            slot_order[slot_id]
            if slot_id is not None
            else len(options) + (0 if document["doc_type"] in ("noa", "reassessment") else 1)
        )
        rows.append(
            {
                "index": index,
                "label": label,
                "note": note,
                "reason": document["reason"],
                "proposed_slot_id": slot_id,
                "pages": [
                    {
                        "index": page_index,
                        "file_name": batch.files[batch.pages[page_index]["file_index"]]["name"],
                        "page_in_file": batch.pages[page_index]["page_in_file"],
                    }
                    for page_index in document["pages"]
                ],
                "_sort": (group, document["tax_year"] or 0, index),
            }
        )
    rows.sort(key=lambda row: row.pop("_sort"))
    return {
        "batch_id": batch.id,
        "status": batch.status,
        "classifier": batch.classifier,
        "slots": [{"id": o.slot_id, "slot": o.slot, "years": o.years} for o in options],
        "documents": rows,
    }


# ---------------------------------------------------------------------------
# 2. The applicant confirms
# ---------------------------------------------------------------------------


def get_batch(
    db: Session,
    application: models.Application,
    batch_id: int,
    storage_dir: Path,
    keep_days: int,
) -> models.UploadBatch:
    """This application's batch. One left unconfirmed past `keep_days` is deleted first, even if
    the hourly clean-up hasn't reached it yet."""
    batch = db.scalar(
        select(models.UploadBatch).where(
            models.UploadBatch.id == batch_id,
            models.UploadBatch.application_id == application.id,  # only this application's
        )
    )
    if batch is None:
        raise NotFound()
    too_old = _created(batch) < datetime.now(UTC) - timedelta(days=keep_days)
    if batch.status == "proposed" and too_old:
        folder = expire_batch(db, batch, storage_dir, keep_days)
        db.commit()
        shutil.rmtree(folder, ignore_errors=True)
    return batch


def batch_folder(batch: models.UploadBatch, application, storage_dir: Path) -> Path:
    return storage_dir / str(application.agency_id) / str(application.id) / f"batch-{batch.id}"


def _file_path(batch: models.UploadBatch, application, storage_dir: Path, file_index: int) -> Path:
    return batch_folder(batch, application, storage_dir) / batch.files[file_index]["stored_name"]


def _created(batch: models.UploadBatch) -> datetime:
    # SQLite returns stored times without a zone; we only ever store UTC (models.iso_utc).
    created = batch.created_at
    return created if created.tzinfo else created.replace(tzinfo=UTC)


def _clear(batch: models.UploadBatch) -> None:
    """The row keeps its outline only: no file names, page labels or documents."""
    batch.files, batch.pages, batch.documents = [], [], []


def document_contents(
    batch: models.UploadBatch, document: dict, application, storage_dir: Path
) -> list[bytes]:
    """The files for one document: photos as they are; a PDF whole if the document is the whole
    PDF, otherwise a new PDF with just the document's pages (a PDF holding two notices)."""
    by_file: dict[int, list[int]] = {}
    for page_index in document["pages"]:
        page = batch.pages[page_index]
        by_file.setdefault(page["file_index"], []).append(page["page_in_file"])

    contents = []
    for file_index, page_numbers in by_file.items():
        path = _file_path(batch, application, storage_dir, file_index)
        info = batch.files[file_index]
        if info["content_type"] != "application/pdf" or len(page_numbers) == info["pages"]:
            contents.append(path.read_bytes())
            continue
        with pymupdf.open(path) as source, pymupdf.open() as part:
            for number in page_numbers:
                part.insert_pdf(source, from_page=number - 1, to_page=number - 1)
            contents.append(part.tobytes(garbage=3, deflate=True))
    return contents


def confirm_batch(
    db: Session,
    application: models.Application,
    batch_id: int,
    assignments: dict[int, int | None],
    verifier,
    storage_dir: Path,
    max_bytes: int,
    max_files: int,
    queue_thorough: bool,
    keep_days: int,
) -> list[dict]:
    """
    Upload each document the applicant put in a slot, through upload_document().

      - Every document must have an answer: a slot, or None for "don't use".
      - A slot must be one of this adult's slots.
      - Order: slot A before B; within a slot an NOA before a reassessment, so a reassessment
        ends up current and the pair is flagged, as with single uploads.
      - The audit row records what each document was, the proposed slot and the chosen one.
      - Then the batch's files are deleted (see the top of this file), with a second audit row.
    """
    batch = get_batch(db, application, batch_id, storage_dir, keep_days)
    if batch.status == "expired":
        raise InvalidRequest(
            f"These files were deleted after {keep_days} days because they weren't added to "
            "your application. Please upload them again."
        )
    if batch.status != "proposed":
        raise InvalidRequest("These documents have already been added to your application.")
    if set(assignments) != set(range(len(batch.documents))):
        raise InvalidRequest("Please choose where every document goes (or leave it out).")

    member = next(m for m in application.members if m.id == batch.member_id)
    slots = {slot.id: slot for slot in member.slots}
    if any(slot_id is not None and slot_id not in slots for slot_id in assignments.values()):
        raise InvalidRequest("That slot isn't part of this application.")

    def order(index: int):
        slot = slots[assignments[index]]
        is_reassessment = batch.documents[index]["doc_type"] == "reassessment"
        return (slot.slot, is_reassessment, index)

    chosen = sorted((i for i, s in assignments.items() if s is not None), key=order)
    results = []
    for index in chosen:
        document = batch.documents[index]
        slot = slots[assignments[index]]
        outcome = services.upload_document(
            db,
            application,
            slot,
            document_contents(batch, document, application, storage_dir),
            verifier,
            storage_dir,
            max_bytes=max_bytes,
            max_files=max_files,
            queue_thorough=queue_thorough,
        )
        results.append(
            {
                "index": index,
                "slot_id": slot.id,
                "slot": slot.slot,
                "status": outcome.status,
                "messages": outcome.messages,
                "document_id": outcome.document.id,
            }
        )

    letters = {slot_id: slot.slot for slot_id, slot in slots.items()}
    services.audit(
        db,
        agency_id=application.agency_id,
        application_id=application.id,
        actor="applicant",
        action="batch_confirmed",
        target_type="upload_batch",
        target_id=batch.id,
        # Labels only (type, year, page count), never file names or contents.
        before={
            str(i): {
                "type": d["doc_type"],
                "tax_year": d["tax_year"],
                "pages": len(d["pages"]),
                "slot": letters.get(d["proposed_slot_id"]),
            }
            for i, d in enumerate(batch.documents)
        },
        after={str(i): letters.get(slot_id) for i, slot_id in sorted(assignments.items())},
    )
    services.audit(
        db,
        agency_id=application.agency_id,
        application_id=application.id,
        actor="applicant",
        action="batch_files_deleted",
        target_type="upload_batch",
        target_id=batch.id,
        after={
            "files": len(batch.files),
            "pages": len(batch.pages),
            "not_used": [i for i, slot_id in sorted(assignments.items()) if slot_id is None],
        },
    )
    folder = batch_folder(batch, application, storage_dir)
    batch.status = "confirmed"
    batch.confirmed_at = datetime.now(UTC)
    _clear(batch)
    db.commit()
    shutil.rmtree(folder, ignore_errors=True)  # after the commit, so a failed commit keeps them
    return results


# ---------------------------------------------------------------------------
# Batches nobody confirmed are deleted after 7 days
# ---------------------------------------------------------------------------


def expire_batch(db: Session, batch: models.UploadBatch, storage_dir: Path, keep_days: int) -> Path:
    """Mark one unconfirmed batch expired and clear its row, with an audit row. Returns its
    folder; the caller deletes it after committing."""
    folder = batch_folder(batch, batch.application, storage_dir)
    services.audit(
        db,
        agency_id=batch.application.agency_id,
        application_id=batch.application_id,
        actor="system",
        action="batch_expired",
        target_type="upload_batch",
        target_id=batch.id,
        after={
            "files": len(batch.files),
            "pages": len(batch.pages),
            "documents": len(batch.documents),
            "keep_days": keep_days,
        },
    )
    batch.status = "expired"
    _clear(batch)
    return folder


def purge_expired_batches(
    db: Session, storage_dir: Path, keep_days: int, now: datetime | None = None
) -> int:
    """
    A system job, across all agencies (nothing is returned to anyone): delete every batch left
    unconfirmed for more than `keep_days`. Returns how many. Run at startup and hourly (main.py).
    """
    cutoff = (now or datetime.now(UTC)) - timedelta(days=keep_days)
    expired = db.scalars(
        select(models.UploadBatch).where(
            models.UploadBatch.status == "proposed", models.UploadBatch.created_at < cutoff
        )
    ).all()
    folders = [expire_batch(db, batch, storage_dir, keep_days) for batch in expired]
    db.commit()
    for folder in folders:
        shutil.rmtree(folder, ignore_errors=True)
    return len(folders)


# ---------------------------------------------------------------------------
# Thumbnails, so the applicant can see which page is which
# ---------------------------------------------------------------------------


def page_thumbnail(
    batch: models.UploadBatch, application, storage_dir: Path, page_index: int
) -> bytes:
    if batch.status != "proposed" or not 0 <= page_index < len(batch.pages):
        raise NotFound()  # once confirmed or expired, the files are gone
    page = batch.pages[page_index]
    path = _file_path(batch, application, storage_dir, page["file_index"])
    if batch.files[page["file_index"]]["content_type"] == "application/pdf":
        with pymupdf.open(path) as document:
            pixmap = document[page["page_in_file"] - 1].get_pixmap(dpi=40)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    else:
        with Image.open(path) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
    image.thumbnail((THUMBNAIL_SIDE, THUMBNAIL_SIDE))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=80)
    return buffer.getvalue()
