"""
Saving uploaded files safely.

  - The file type is checked from the first bytes of the file (its "magic number"), not from the
    name or the browser's claim, so a renamed .exe can't pass as a PDF.
  - Stored under a random name inside the agency/application folder; the uploaded name is never
    used in a path (no path tricks like "../../etc").
  - Size and count limits keep one upload from filling the disk.
  - Photos lose their metadata (EXIF, XMP, comments), so their location and camera details
    don't travel with them (decision 66):
      - JPEG: the metadata is cut out and the pixels are left exactly as they were, keeping only
        the phone's rotation tag so the photo still shows upright. Saving the photo again would
        change its pixels slightly, and on real photos that was enough to change what the OCR
        read (3 of 11 photographed NOAs).
      - PNG: saved again (lossless, so the pixels don't change), turned upright first.
      - HEIC (the iPhone camera's default; decision 63): converted to an upright JPEG, which
        every checker and every browser can read. This one has to be saved again.
    PDFs are stored as they are.
"""

import io
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import ExifTags, Image, ImageOps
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

# JPEG segments kept when the metadata is cut out: the JFIF header (APP0) and Adobe's colour
# flag (APP14), which decoding can need. Every other APP1-APP15 segment (EXIF with the
# location, XMP, IPTC, colour profile, the iPhone's extra pictures) and comments (COM) go.
JPEG_KEEP = {0xE0, 0xEE}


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


def clean_photo(data: bytes, image_format: str) -> bytes:
    """
    The photo upright, saved again as `image_format` ("JPEG" for HEIC, or "PNG") with no
    metadata: no location, no camera details, no comments. Pillow carries some of these over on
    save unless they're removed, so the image's info is emptied first. A PNG keeps its
    transparency.
    """
    try:
        with Image.open(io.BytesIO(data)) as opened:
            upright = ImageOps.exif_transpose(opened)
            upright.load()
    except Exception as exc:  # a damaged or fake file, or one too large to open safely
        raise UploadRejected("One of the photos couldn't be opened. Please try again.") from exc
    if image_format == "JPEG" and upright.mode != "RGB":
        upright = upright.convert("RGB")
    transparency = upright.info.get("transparency") if image_format == "PNG" else None
    upright.info = {}
    buffer = io.BytesIO()
    if image_format == "JPEG":
        upright.save(buffer, format="JPEG", quality=JPEG_QUALITY)
    elif transparency is not None:
        upright.save(buffer, format="PNG", transparency=transparency)
    else:
        upright.save(buffer, format="PNG")
    return buffer.getvalue()


def heic_to_jpeg(data: bytes) -> bytes:
    """An iPhone photo as an upright JPEG with no metadata (no location, no camera details)."""
    return clean_photo(data, "JPEG")


def _jpeg_segments(data: bytes):
    """Each part of a JPEG as (marker, bytes), from after the start marker to the end marker.
    Raises ValueError if the file doesn't follow the format."""
    pos = 2
    while pos + 2 <= len(data):
        if data[pos] != 0xFF:
            raise ValueError("expected a marker")
        marker = data[pos + 1]
        if marker == 0xFF:  # padding before a marker
            pos += 1
            continue
        if marker == 0xD9:  # end of image; anything after it (extra pictures) is dropped
            yield marker, data[pos : pos + 2]
            return
        if 0xD0 <= marker <= 0xD7:  # restart markers carry no length
            yield marker, data[pos : pos + 2]
            pos += 2
            continue
        end = pos + 2 + int.from_bytes(data[pos + 2 : pos + 4], "big")
        if marker == 0xDA:  # start of scan: the compressed pixels follow, up to the next marker
            while True:
                end = data.index(b"\xff", end)
                if data[end + 1] == 0x00 or 0xD0 <= data[end + 1] <= 0xD7:
                    end += 2  # an escaped 0xFF or a restart marker inside the pixels
                    continue
                break
        yield marker, data[pos:end]
        pos = end
    raise ValueError("no end marker")


def strip_jpeg(data: bytes) -> bytes:
    """
    The JPEG with its metadata cut out and its pixels untouched: no EXIF, XMP or comments, and
    nothing after the picture, only a rotation tag if it had one, so it still shows upright.
    """
    try:
        with Image.open(io.BytesIO(data)) as opened:
            opened.load()  # refuse a damaged or oversized photo, as for HEIC
            orientation = opened.getexif().get(ExifTags.Base.Orientation, 1)
        kept = [
            segment
            for marker, segment in _jpeg_segments(data)
            if not (0xE0 <= marker <= 0xEF or marker == 0xFE) or marker in JPEG_KEEP
        ]
    except Exception as exc:
        raise UploadRejected("One of the photos couldn't be opened. Please try again.") from exc
    result = bytearray(b"\xff\xd8")
    if orientation in range(2, 9):
        exif = Image.Exif()
        exif[ExifTags.Base.Orientation] = orientation
        payload = exif.tobytes()  # starts with "Exif\0\0", as an APP1 segment must
        result += b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload
    for segment in kept:
        result += segment
    return bytes(result)


def without_metadata(data: bytes, content_type: str) -> tuple[bytes, str, str]:
    """What is stored for an upload of this type: (bytes, content type, file extension)."""
    if content_type == HEIC_TYPE:
        return heic_to_jpeg(data), "image/jpeg", ".jpg"
    if content_type == "image/jpeg":
        return strip_jpeg(data), content_type, ".jpg"
    if content_type == "image/png":
        return clean_photo(data, "PNG"), content_type, ".png"
    return data, content_type, ".pdf"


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
        content_type, _ = detect_type(data[:16])
        checked.append(without_metadata(data, content_type))

    folder.mkdir(parents=True, exist_ok=True)
    stored = []
    for data, content_type, extension in checked:
        name = f"{uuid.uuid4().hex}{extension}"
        path = folder / name
        path.write_bytes(data)
        stored.append(StoredFile(path, name, content_type, len(data)))
    return stored
