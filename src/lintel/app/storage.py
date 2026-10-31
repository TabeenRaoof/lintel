"""
Saving uploaded files safely.

  - The file type is checked from the first bytes of the file (its "magic number"), not from the
    name or the browser's claim, so a renamed .exe can't pass as a PDF.
  - Stored under a random name inside the agency/application folder; the uploaded name is never
    used in a path (no path tricks like "../../etc").
  - Size and count limits keep one upload from filling the disk.
"""

import uuid
from dataclasses import dataclass
from pathlib import Path

ALLOWED_TYPES = {
    b"%PDF-": ("application/pdf", ".pdf"),
    b"\xff\xd8\xff": ("image/jpeg", ".jpg"),
    b"\x89PNG\r\n\x1a\n": ("image/png", ".png"),
}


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
    raise UploadRejected("Only PDF, JPEG and PNG files can be uploaded.")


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
        checked.append((data, *detect_type(data[:16])))

    folder.mkdir(parents=True, exist_ok=True)
    stored = []
    for data, content_type, extension in checked:
        name = f"{uuid.uuid4().hex}{extension}"
        path = folder / name
        path.write_bytes(data)
        stored.append(StoredFile(path, name, content_type, len(data)))
    return stored
