"""
Saving uploaded files safely.

  - The file type is checked from the first bytes of the file (its "magic number"), not from the
    name or the browser's claim, so a renamed .exe can't pass as a PDF.
  - Stored under a random name inside the agency/application folder; the uploaded name is never
    used in a path (no path tricks like "../../etc").
  - Size and count limits keep one upload from filling the disk.
  - iPhone photos (HEIC, the camera's default) are converted to JPEG on arrival (decision 63):
    turned upright from the phone's rotation tag, and saved without the photo's metadata, so
    its location doesn't travel with it. Every checker and every browser can then read it.
"""

import io
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()  # lets Pillow open HEIC files

ALLOWED_TYPES = {
    b"%PDF-": ("application/pdf", ".pdf"),
    b"\xff\xd8\xff": ("image/jpeg", ".jpg"),
    b"\x89PNG\r\n\x1a\n": ("image/png", ".png"),
}

# HEIC/HEIF: bytes 4-8 are "ftyp", then the brand. iPhones write "heic" (or "heix", "mif1").
HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}
HEIC_TYPE = "image/heic"
JPEG_QUALITY = 92


class UploadRejected(ValueError):
    """The upload can't be accepted (wrong type, too big, too many files)."""


@dataclass
class StoredFile:
    path: Path
    stored_name: str
    content_type: str
    size_bytes: int


def detect_type(first_bytes: bytes) -> tuple[str, str]:
    for magic, (content_type, extension) in ALLOWED_TYPES.items():
        if first_bytes.startswith(magic):
            return content_type, extension
    if first_bytes[4:8] == b"ftyp" and first_bytes[8:12] in HEIC_BRANDS:
        return HEIC_TYPE, ".heic"
    raise UploadRejected("Only PDF, JPEG, PNG and HEIC files can be uploaded.")


def heic_to_jpeg(data: bytes) -> bytes:
    """An iPhone photo as an upright JPEG with no metadata (no location, no camera details)."""
    try:
        with Image.open(io.BytesIO(data)) as opened:
            upright = ImageOps.exif_transpose(opened).convert("RGB")
    except Exception as exc:  # a damaged or fake HEIC
        raise UploadRejected("One of the photos couldn't be opened. Please try again.") from exc
    buffer = io.BytesIO()
    upright.save(buffer, format="JPEG", quality=JPEG_QUALITY)  # no exif= argument: none kept
    return buffer.getvalue()


def store_files(
    contents: list[bytes], folder: Path, max_bytes: int, max_files: int
) -> list[StoredFile]:
    if not contents:
        raise UploadRejected("Please choose at least one file.")
    if len(contents) > max_files:
        raise UploadRejected(f"Please upload at most {max_files} files at once.")

    # Check everything before writing anything.
    checked = []
    for data in contents:
        if len(data) > max_bytes:
            raise UploadRejected(f"Each file must be under {max_bytes // (1024 * 1024)} MB.")
        if len(data) == 0:
            raise UploadRejected("One of the files is empty.")
        content_type, extension = detect_type(data[:16])
        if content_type == HEIC_TYPE:
            data, content_type, extension = heic_to_jpeg(data), "image/jpeg", ".jpg"
        checked.append((data, content_type, extension))

    folder.mkdir(parents=True, exist_ok=True)
    stored = []
    for data, content_type, extension in checked:
        name = f"{uuid.uuid4().hex}{extension}"
        path = folder / name
        path.write_bytes(data)
        stored.append(StoredFile(path, name, content_type, len(data)))
    return stored
