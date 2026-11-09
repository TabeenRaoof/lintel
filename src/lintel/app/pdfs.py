"""
One PDF per slot, made on request (decision 68): what the applicant downloads from their link and
what the caseworker opens.

  - Made when asked for, from the stored files. Nothing new is stored, and the checks keep reading
    the original photos (saving a photo again changes what the OCR reads; decision 66).
  - Photos go in as they are: a JPEG is embedded byte for byte and turned upright by its page,
    not by saving it again. A PDF's pages are copied in without its own metadata (author,
    software).
  - What goes in: the slot's current document (any slot, the optional ones too). When that is a
    reassessment paired with an NOA for the same year (services.reassessment_pair), the NOA comes
    first, then the reassessment. Each is still checked on its own; the PDF only puts them
    together.
  - Each photo becomes a page the shape of the photo, scaled to fit a Letter page (8.5 x 11 in).
"""

import io
from pathlib import Path

import pymupdf
from PIL import ExifTags, Image, ImageOps

from lintel.app import models, services
from lintel.verification.contract import DocumentClass

LETTER = (612, 792)  # width and height in points (1/72 inch)

# The phone's rotation tag -> the counter-clockwise turn (PyMuPDF's direction) that shows the
# photo upright. 6 means "turn 90 degrees clockwise to view", which is 270 counter-clockwise.
TURNS = {1: 0, 3: 180, 6: 270, 8: 90}


def slot_notices(slot: models.DocumentSlot) -> list[models.Document]:
    """The documents in the slot's PDF, in order (see the top of this file)."""
    current = services.current_document(slot)
    if current is None:
        return []
    if not services.reassessment_pair(slot):
        return [current]
    year = services.latest_check(current, "fast").tax_year
    paired = [
        document
        for document in slot.documents
        if document.status == "replaced"
        and (check := services.latest_check(document, "fast")) is not None
        and check.document_class == DocumentClass.NOA
        and check.tax_year == year
    ]
    return [paired[-1], current] if paired else [current]  # the latest such NOA


def slot_year(slot: models.DocumentSlot) -> int:
    application = slot.member.application
    return services.years_for_slot(services.slot_requirements(application)[slot.slot])[0]


def slot_title(slot: models.DocumentSlot) -> str:
    if not services.is_checked(slot):
        return services.OPTIONAL_SLOTS[slot.slot]
    return f"Notice of Assessment, tax year {slot_year(slot)}"


def pdf_filename(slot: models.DocumentSlot) -> str:
    """No names in it: the file may be saved, emailed or printed."""
    if not services.is_checked(slot):
        return services.OPTIONAL_SLOTS[slot.slot].lower().replace(" ", "-") + ".pdf"
    return f"notice-of-assessment-{slot_year(slot)}.pdf"


def slot_pdf(slot: models.DocumentSlot, storage_dir: Path) -> bytes | None:
    """The slot's PDF, or None if nothing is on file."""
    notices = slot_notices(slot)
    if not notices:
        return None
    application = slot.member.application
    pdf = pymupdf.open()
    for document in notices:
        folder = storage_dir / str(application.agency_id) / str(application.id) / str(document.id)
        for stored in sorted(document.files, key=lambda item: item.page_order):
            try:
                if stored.content_type == "application/pdf":
                    _add_pdf(pdf, folder / stored.stored_name)
                else:
                    _add_photo(pdf, (folder / stored.stored_name).read_bytes())
            except Exception:  # a damaged file shouldn't hide the rest
                _add_notice(pdf, "One file couldn't be added here. The original is still on file.")
    pdf.set_metadata(
        {
            "title": slot_title(slot),
            "creator": "Lintel",
            "producer": "Lintel",
        }
    )
    data = pdf.tobytes(garbage=3, deflate=True)
    pdf.close()
    return data


def _add_pdf(pdf: pymupdf.Document, path: Path) -> None:
    with pymupdf.open(path) as source:
        if source.needs_pass:
            _add_notice(pdf, "One file is password-protected and couldn't be added here.")
            return
        pdf.insert_pdf(source)


def _add_photo(pdf: pymupdf.Document, data: bytes) -> None:
    with Image.open(io.BytesIO(data)) as image:
        orientation = image.getexif().get(ExifTags.Base.Orientation, 1)
        if orientation in TURNS:
            turn, (width, height) = TURNS[orientation], image.size
        else:  # a mirrored photo (rare): embed an upright copy, saved losslessly, instead
            upright = ImageOps.exif_transpose(image)
            buffer = io.BytesIO()
            upright.save(buffer, format="PNG")
            data, turn, (width, height) = buffer.getvalue(), 0, upright.size
    if turn in (90, 270):
        width, height = height, width
    scale = min(LETTER[0] / width, LETTER[1] / height)
    page = pdf.new_page(width=width * scale, height=height * scale)
    page.insert_image(page.rect, stream=data, rotate=turn)


def _add_notice(pdf: pymupdf.Document, text: str) -> None:
    page = pdf.new_page(width=LETTER[0], height=LETTER[1])
    page.insert_text((72, 96), text, fontsize=12)
