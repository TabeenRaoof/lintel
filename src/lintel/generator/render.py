"""
Scanned and phone-photo versions of synthetic documents (T7).

Real applicants upload three kinds of file, and every checker does best on the first:
  - text PDFs (downloaded from My Account): the generator's PDFs as they are,
  - scanned PDFs: page images inside a PDF, no text layer, slightly crooked, a little noisy,
  - phone photos: one image per page, on a table, in perspective, unevenly lit, sometimes
    rotated sideways, blurred, JPEG-compressed.

A small share of photos are degraded on purpose until they're unreadable (very blurry or very
dark). Those are labelled true_readable=False, so the evaluation can check that the readability
check catches them.
"""

import io
import random
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from PIL import Image

from lintel.generator.stamp import PAGE_HEIGHT, PAGE_WIDTH, STAMP_TEXT


def render_pages(pdf_path: Path, dpi: int = 150) -> list[np.ndarray]:
    """Each page as an RGB image (numpy array, height x width x 3)."""
    images = []
    with pymupdf.open(pdf_path) as document:
        for page in document:
            pixmap = page.get_pixmap(dpi=dpi)
            image = np.frombuffer(pixmap.samples, dtype=np.uint8)
            images.append(image.reshape(pixmap.height, pixmap.width, pixmap.n)[:, :, :3].copy())
    return images


def _jpeg_bytes(image: np.ndarray, quality: int) -> bytes:
    buffer = io.BytesIO()
    Image.fromarray(image).save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


def _rotate_small(image: np.ndarray, degrees: float, border=(255, 255, 255)) -> np.ndarray:
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), degrees, 1.0)
    return cv2.warpAffine(image, matrix, (width, height), borderValue=border)


# ---------------------------------------------------------------------------
# Scanned PDF
# ---------------------------------------------------------------------------


def make_scanned_pdf(pages: list[np.ndarray], out_path: Path, rng: random.Random) -> None:
    """Grey, slightly crooked, slightly noisy page images in a PDF with no text layer."""
    np_rng = np.random.default_rng(rng.randint(0, 2**31))
    document = pymupdf.open()
    for image in pages:
        grey = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        grey = _rotate_small(grey, rng.uniform(-1.5, 1.5), border=255)
        noise = np_rng.normal(0, rng.uniform(3, 9), grey.shape)
        grey = np.clip(grey.astype(np.float32) + noise, 0, 255).astype(np.uint8)
        rgb = cv2.cvtColor(grey, cv2.COLOR_GRAY2RGB)
        page = document.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
        page.insert_image(page.rect, stream=_jpeg_bytes(rgb, quality=rng.randint(55, 80)))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    document.save(out_path, garbage=3, deflate=True)


# ---------------------------------------------------------------------------
# Phone photos
# ---------------------------------------------------------------------------


def _table_background(height: int, width: int, rng: random.Random) -> np.ndarray:
    """A plain, slightly textured surface for the page to lie on."""
    np_rng = np.random.default_rng(rng.randint(0, 2**31))
    base = np.array([rng.randint(60, 170), rng.randint(50, 150), rng.randint(40, 130)], np.float32)
    texture = np_rng.normal(0, 12, (height, width, 1)).astype(np.float32)
    background = np.clip(base + texture, 0, 255).astype(np.uint8)
    return cv2.GaussianBlur(background, (0, 0), 3)


TURNS = {
    "rotated_90": cv2.ROTATE_90_CLOCKWISE,
    "rotated_270": cv2.ROTATE_90_COUNTERCLOCKWISE,
    "rotated_180": cv2.ROTATE_180,
}


def photograph(
    page: np.ndarray, rng: random.Random, unreadable: bool = False, turn: str | None = None
) -> tuple[np.ndarray, list[str]]:
    """
    Turn a clean page image into a phone-style photo. Returns the photo and tags describing
    what was done (e.g. "rotated_90").

    `turn` forces the orientation ("upright" or a key of TURNS) instead of a random one; the demo
    pack uses it so a sideways photo is always sideways.
    """
    tags: list[str] = []
    page_h, page_w = page.shape[:2]

    # 1. Lay the page on a table with a margin, then view it in perspective (corners jittered).
    margin = int(0.08 * max(page_h, page_w))
    canvas_h, canvas_w = page_h + 2 * margin, page_w + 2 * margin
    canvas = _table_background(canvas_h, canvas_w, rng)
    jitter = 0.035 * page_w
    source = np.float32([[0, 0], [page_w, 0], [page_w, page_h], [0, page_h]])
    target = np.float32(
        [
            [margin + rng.uniform(-jitter, jitter), margin + rng.uniform(-jitter, jitter)]
            for _ in range(4)
        ]
    ) + np.float32([[0, 0], [page_w, 0], [page_w, page_h], [0, page_h]])
    matrix = cv2.getPerspectiveTransform(source, target)
    warped = cv2.warpPerspective(page, matrix, (canvas_w, canvas_h))
    mask = cv2.warpPerspective(
        np.full((page_h, page_w), 255, np.uint8), matrix, (canvas_w, canvas_h)
    )
    photo = np.where(mask[:, :, None] > 0, warped, canvas)

    # 2. Uneven light: a gradient across the photo, and sometimes a soft shadow.
    gradient = np.linspace(rng.uniform(0.75, 1.0), rng.uniform(0.9, 1.1), canvas_w, np.float32)
    lighting = np.tile(gradient, (canvas_h, 1))
    if rng.random() < 0.35:
        shadow_x = rng.randint(0, canvas_w // 2)
        lighting[:, shadow_x : shadow_x + canvas_w // 3] *= rng.uniform(0.65, 0.85)
        lighting = cv2.GaussianBlur(lighting, (0, 0), 25)
    photo = np.clip(photo.astype(np.float32) * lighting[:, :, None], 0, 255).astype(np.uint8)

    # 3. Slight hand-held blur.
    sigma = rng.uniform(0.0, 1.1)
    if sigma > 0.2:
        photo = cv2.GaussianBlur(photo, (0, 0), sigma)

    # 4. Deliberately unreadable: heavy blur or very dark.
    if unreadable:
        if rng.random() < 0.6:
            photo = cv2.GaussianBlur(photo, (0, 0), rng.uniform(4.0, 7.0))
            tags.append("degraded:blur")
        else:
            photo = np.clip(photo.astype(np.float32) * rng.uniform(0.10, 0.22), 0, 255)
            photo = photo.astype(np.uint8)
            tags.append("degraded:dark")

    # 5. Sometimes taken sideways or upside down (the checker must fix rotation first). The
    #    random draws are the same whether or not `turn` is given, so seeded datasets don't change.
    draw = rng.random()
    if draw < 0.08:
        random_turn = "rotated_90"
    elif draw < 0.14:
        random_turn = "rotated_270"
    elif draw < 0.17:
        random_turn = "rotated_180"
    else:
        random_turn = "upright"
    tilt = rng.uniform(-4, 4) if random_turn == "upright" else 0.0
    turn = turn or random_turn
    if turn in TURNS:
        photo = cv2.rotate(photo, TURNS[turn])
        tags.append(turn)
    else:
        photo = _rotate_small(photo, tilt, border=(90, 80, 70))

    return photo, tags


def save_photos(
    pages: list[np.ndarray],
    out_dir: Path,
    stem: str,
    rng: random.Random,
    unreadable: bool = False,
    turns: list[str | None] | None = None,
) -> tuple[list[str], list[str]]:
    """Photograph each page into its own JPEG. Returns (file names, tags).

    `turns` optionally fixes each page's orientation (see photograph()); None keeps it random.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    names, all_tags = [], []
    turns = turns or [None] * len(pages)
    for number, (page, turn) in enumerate(zip(pages, turns, strict=True), start=1):
        photo, tags = photograph(page, rng, unreadable=unreadable, turn=turn)
        name = f"{stem}-p{number}.jpg"
        (out_dir / name).write_bytes(_jpeg_bytes(photo, quality=rng.randint(60, 90)))
        names.append(name)
        all_tags += tags
    return names, sorted(set(all_tags))


# ---------------------------------------------------------------------------
# Photos of things that aren't documents
# ---------------------------------------------------------------------------


def make_non_document_photo(out_path: Path, rng: random.Random) -> None:
    """
    A stand-in for "a photo of something else": blobs and shapes on a textured background.
    It carries the same SPECIMEN stamp text, centred, like every other synthetic image.
    """
    height, width = 1400, 1100
    image = _table_background(height, width, rng)
    for _ in range(rng.randint(4, 12)):
        colour = tuple(
            int(c) for c in np.random.default_rng(rng.randint(0, 2**31)).integers(0, 255, 3)
        )
        centre = (rng.randint(0, width), rng.randint(0, height))
        if rng.random() < 0.5:
            cv2.circle(image, centre, rng.randint(40, 300), colour, -1)
        else:
            corner = (centre[0] + rng.randint(-300, 300), centre[1] + rng.randint(-300, 300))
            cv2.rectangle(image, centre, corner, colour, -1)
    image = cv2.GaussianBlur(image, (0, 0), rng.uniform(1, 4))

    # The stamp, same text and angle as on the documents: draw the text on an empty mask, rotate
    # the mask, then lighten the photo where the mask is set.
    mask = np.zeros((height, width), np.uint8)
    text_size = cv2.getTextSize(STAMP_TEXT, cv2.FONT_HERSHEY_DUPLEX, 4.0, 10)[0]
    origin = ((width - text_size[0]) // 2, (height + text_size[1]) // 2)
    cv2.putText(mask, STAMP_TEXT, origin, cv2.FONT_HERSHEY_DUPLEX, 4.0, 255, 10)
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), 35, 1.0)
    mask = cv2.warpAffine(mask, matrix, (width, height))
    alpha = (mask.astype(np.float32) / 255.0 * 0.35)[:, :, None]
    stamped = (image * (1 - alpha) + 210 * alpha).astype(np.uint8)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(_jpeg_bytes(stamped, quality=rng.randint(60, 90)))
