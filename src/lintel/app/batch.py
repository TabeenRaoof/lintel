"""
Batch upload for one adult (decision 62).

  1. create_batch(): store the files (same safety rules as any upload), set aside files that
     repeat another file's pages (find_repeats), label every other page (the page classifier),
     group the pages into documents (grouping.py) and propose a slot for each document
     (propose_slot). All of it plain code but the page labels (sort_files). Nothing goes into a
     slot yet.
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

The parts worth reading closely (Walkthrough): propose_slot(), find_repeats() and
confirm_batch().
"""

import hashlib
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
from lintel.verification.pages import (
    BLANK_PAGE,
    MODEL_NOT_NOA,
    BatchFile,
    PageReading,
    PageType,
    TooManyPages,
)
from lintel.verification.rules import PROOF_OF_INCOME

THUMBNAIL_SIDE = 320


class BatchFailed(RuntimeError):
    """The page classifier couldn't run (e.g. the model server is down): our failure."""


@dataclass
class SlotOption:
    slot_id: int
    slot: str  # "A" or "B" (NOAs), "P" or "I" (optional, services.OPTIONAL_SLOTS)
    years: list[int]  # the preferred year first; none for an optional slot


# ---------------------------------------------------------------------------
# Proposing a slot for each document
# ---------------------------------------------------------------------------


def propose_slot(document: GroupedDocument, options: list[SlotOption]) -> tuple[int | None, str]:
    """
    (slot id or None, reason). Only a readable document gets a slot.

    A Proof of Income Statement (the rules read its title) goes to slot P.

    An NOA or reassessment with a tax year goes to
      1. the slot whose preferred year is the document's year,
      2. else a slot that also accepts that year (the early-year window),
      3. else none: "wrong_year".
    No year: "year_not_found", or "years_differ" when its pages show different years.
    Two documents may get the same slot (an NOA and its reassessment): both are uploaded, the
    reassessment last, and the existing rule flags the pair for the caseworker.

    Anything else gets no slot: "not_noa" when the rules named it (a T4, a letter) and the
    application doesn't ask for it, "unmatched" when nothing named it. That may be an ID:
    nothing recognises an ID (we never make test IDs), so the applicant chooses slot I. A model
    only ever says "not an NOA", and its type for such a page is a guess (gemma3:4b called an
    invoice a tax document), so it doesn't count as knowing.
    """
    if not document.readable:
        return None, "unreadable"
    if document.looks_like == PROOF_OF_INCOME:
        slot_p = next((option for option in options if option.slot == "P"), None)
        return (slot_p.slot_id, "matches") if slot_p else (None, "not_noa")
    if not document.is_noa:
        named = document.looks_like not in (None, MODEL_NOT_NOA, BLANK_PAGE)
        return None, "not_noa" if named else "unmatched"
    year = document.tax_year
    if year is None:
        # Its pages may show years that tie (grouping.GroupedDocument.tax_year).
        return None, "years_differ" if len(document.years) > 1 else "year_not_found"
    noa_options = [option for option in options if option.years]
    for option in noa_options:
        if option.years[0] == year:
            return option.slot_id, "matches"
    for option in noa_options:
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
    is_noa = document["doc_type"] in ("noa", "reassessment")
    label = TYPE_LABELS[PageType(document["doc_type"])]
    if document["looks_like"] and not is_noa:
        label = document["looks_like"][:1].upper() + document["looks_like"][1:]
    # A year only after an NOA: after "Not a Notice of Assessment" it would read as "not the
    # 2024 NOA", and a T4 has a year of its own.
    if document["tax_year"] is not None and is_noa:
        label = f"{label}, tax year {document['tax_year']}"
    # Rows tagged in the table (BatchUpload.tsx): "not_noa" ("Not part of this application"),
    # "unmatched" ("Not recognised") and "duplicate" ("Duplicate").
    notes = {
        "matches": None,
        "not_noa": 'Set to "Don\'t use". If this application asks for it, choose where it goes.',
        "unmatched": (
            "We couldn't tell what this is, so it's set to \"Don't use\". If it's your ID or "
            'status document, choose that under "Use for".'
        ),
        "duplicate": (
            f"The same pages as {document.get('duplicate_of')}, so it's set to \"Don't use\"."
        ),
        "year_not_found": "We couldn't read the tax year. Choose the year it's for.",
        "years_differ": "We read different tax years on its pages. Choose the year it's for.",
        "wrong_year": f"This application needs tax years {years_text}.",
    }
    return label, notes[reason]


def slot_options(member: models.HouseholdMember, application: models.Application):
    requirements = services.slot_requirements(application)
    return [
        SlotOption(slot.id, slot.slot, services.slot_years(slot, requirements))
        for slot in services.ordered_slots(member)
    ]


# ---------------------------------------------------------------------------
# 1. Upload, label, group, propose
# ---------------------------------------------------------------------------


def page_fingerprints(file: BatchFile) -> list[str]:
    """One fingerprint per page, equal only for exactly the same page: a photo's stored bytes
    (its metadata is already gone, so the same photo saved twice matches), a PDF page's pixels
    (so the same page in two PDF files matches). A PDF that won't open counts as one page; the
    page classifier then says what's wrong with it."""
    whole_file = [hashlib.sha256(file.path.read_bytes()).hexdigest()]
    if not file.is_pdf:
        return whole_file
    try:
        document = pymupdf.open(file.path)
    except pymupdf.FileDataError:
        return whole_file
    with document:
        if document.needs_pass:
            raise ValueError("The PDF is password-protected.")
        return [hashlib.sha256(page.get_pixmap(dpi=72).samples).hexdigest() for page in document]


def find_repeats(fingerprints: list[list[str]]) -> dict[int, int]:
    """
    {file: the file it repeats}. A file repeats another when every one of its pages is also in
    the other, and the other is longer, or as long and chosen first. So of two copies the first
    stays, and a PDF holding page 1 alone repeats a PDF holding pages 1 to 3. Only exact copies:
    a second photo of the same page is a new photo, and stays.
    """
    repeats: dict[int, int] = {}
    for mine, my_pages in enumerate(fingerprints):
        for theirs, their_pages in enumerate(fingerprints):
            if theirs == mine or theirs in repeats:
                continue
            longer = len(their_pages) > len(my_pages) or (
                len(their_pages) == len(my_pages) and theirs < mine
            )
            if longer and set(my_pages) <= set(their_pages):
                repeats[mine] = theirs
                break
    return repeats


def _row(
    pages: list[PageReading], document: GroupedDocument, slot_id, reason, duplicate_of=None
) -> dict:
    """One document as the batch stores it."""
    return {
        "pages": [pages.index(page) for page in document.pages],
        "doc_type": document.doc_type.value,
        "tax_year": document.tax_year,
        "readable": document.readable,
        "looks_like": document.looks_like,
        "proposed_slot_id": slot_id,
        "reason": reason,
        "duplicate_of": duplicate_of,  # the file it repeats, for the table's note
    }


def _keep_the_copy_that_fits(
    repeats: dict[int, int], pages: list[PageReading], files: list[BatchFile]
) -> None:
    """Among identical photos, keep (take out of `repeats`) the one whose grouping makes the
    fewest documents; on a tie, the first chosen. Changes `repeats` in place."""
    for original in sorted(set(repeats.values())):
        copies = sorted(
            [original]
            + [index for index, of in repeats.items() if of == original and not files[index].is_pdf]
        )
        if len(copies) < 2 or files[original].is_pdf:
            continue

        documents_if_kept = {}
        for keep in copies:
            left_out = (set(repeats) | set(copies)) - {keep}
            grouped = group_pages(
                [page for page in pages if page.file_index not in left_out], files
            )
            documents_if_kept[keep] = len(grouped)
        best = min(copies, key=lambda keep: (documents_if_kept[keep], keep))
        for index in copies:
            if index == best:
                repeats.pop(index, None)
            else:
                repeats[index] = best


def sort_files(
    files: list[BatchFile], names: list[str], classifier, options: list[SlotOption]
) -> tuple[list[PageReading], list[dict]]:
    """
    Every page's labels, in upload order, and the documents with a proposed slot each.

    A file that repeats another (find_repeats) isn't labelled again: its pages take the labels of
    the pages they repeat, it stays out of grouping, and it becomes a document of its own,
    "duplicate", with no slot proposed. The applicant can still choose one.

    Of identical photos, the one kept is the one that joins its notice's other photos, since
    photos group in the order they were chosen: a copy named "IMG_4521.jpg" comes first in a
    file picker, away from the rest of its notice (_keep_the_copy_that_fits).
    """
    fingerprints = [page_fingerprints(file) for file in files]
    repeats = find_repeats(fingerprints)
    kept = [index for index in range(len(files)) if index not in repeats]

    by_file: dict[int, list[PageReading]] = {index: [] for index in range(len(files))}
    for page in classifier.classify([files[index] for index in kept]):
        index = kept[page.file_index]
        by_file[index].append(page.model_copy(update={"file_index": index}))
    for index, original in repeats.items():
        same = dict(zip(fingerprints[original], by_file[original], strict=True))
        by_file[index] = [
            same[fingerprint].model_copy(update={"file_index": index, "page_in_file": number})
            for number, fingerprint in enumerate(fingerprints[index], start=1)
        ]
    pages = [page for index in range(len(files)) for page in by_file[index]]
    _keep_the_copy_that_fits(repeats, pages, files)
    kept = [index for index in range(len(files)) if index not in repeats]

    documents = [
        _row(pages, document, *propose_slot(document, options))
        for document in group_pages([page for page in pages if page.file_index in kept], files)
    ]
    for index, original in sorted(repeats.items()):
        copy = GroupedDocument(pages=by_file[index])
        documents.append(_row(pages, copy, None, "duplicate", duplicate_of=names[original]))
    return pages, documents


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
    shown = [(name or "file")[:120] for name in names]  # in the table only, never in a path

    try:
        pages, documents = sort_files(files, shown, classifier, slot_options(member, application))
    except (TooManyPages, ValueError) as exc:  # too many pages, a password-protected PDF
        raise UploadRejected(str(exc)) from exc
    except Exception as exc:
        raise BatchFailed(f"{type(exc).__name__}: {exc}") from exc

    batch.files = [
        {
            "stored_name": item.stored_name,
            "content_type": item.content_type,
            "size_bytes": item.size_bytes,
            "name": name,
            "pages": sum(1 for page in pages if page.file_index == index),
        }
        for index, (item, name) in enumerate(zip(stored, shown, strict=True))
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
            "duplicates": sum(document["reason"] == "duplicate" for document in documents),
            "classifier": classifier.name,
        },
    )
    db.commit()
    return batch


def batch_view(batch: models.UploadBatch, application: models.Application) -> dict:
    """The proposal as the applicant's table shows it, sorted: by slot (A, B, P, I), then the
    NOAs with no slot yet, then everything else, then the duplicates; by tax year within each."""
    member = next(m for m in application.members if m.id == batch.member_id)
    options = slot_options(member, application)
    requirements = services.slot_requirements(application)
    slot_order = {option.slot_id: n for n, option in enumerate(options)}

    rows = []
    for index, document in enumerate(batch.documents):
        label, note = describe(document, options)
        slot_id = document["proposed_slot_id"]
        if slot_id is not None:
            group = slot_order[slot_id]
        elif document["reason"] == "duplicate":
            group = len(options) + 2
        else:
            group = len(options) + (0 if document["doc_type"] in ("noa", "reassessment") else 1)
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
        "slots": [
            services.slot_fields(slot, requirements) for slot in services.ordered_slots(member)
        ],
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
      - The documents put in one optional slot are added as one upload, so none replaces
        another (a passport and a PR card, both "ID or status document").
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
    uploads: list[list[int]] = []  # the documents in each upload, in order
    by_optional_slot: dict[int, list[int]] = {}
    for index in chosen:
        slot = slots[assignments[index]]
        if services.is_checked(slot):
            uploads.append([index])
        elif slot.id in by_optional_slot:
            by_optional_slot[slot.id].append(index)
        else:
            by_optional_slot[slot.id] = [index]
            uploads.append(by_optional_slot[slot.id])

    results = []
    for indexes in uploads:
        slot = slots[assignments[indexes[0]]]
        contents = [
            content
            for index in indexes
            for content in document_contents(
                batch, batch.documents[index], application, storage_dir
            )
        ]
        outcome = services.upload_document(
            db,
            application,
            slot,
            contents,
            verifier,
            storage_dir,
            max_bytes=max_bytes,
            max_files=max_files,
            queue_thorough=queue_thorough,
        )
        results.append(
            {
                "index": indexes[0],
                "documents": indexes,
                "slot_id": slot.id,
                "slot": slot.slot,
                "slot_name": services.OPTIONAL_SLOTS.get(slot.slot, f"Slot {slot.slot}"),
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
