"""
The OCR backend: page images -> fix rotation -> sharpness score -> Tesseract OCR -> the same rules.

For scans and photos, which have no text layer. Each page goes through:
  1. Load. Phone photos often store "rotate me" in a tag (EXIF) instead of rotating the pixels,
     so that tag is applied first. PDF pages are rendered to images.
  2. Blank check. A page with almost no variation in brightness is blank.
  3. Find the page in a photo and flatten it (like a scanner app), then fix rotation (Decided
     edge case: "image rotated or sideways"). A landscape image of a portrait page is sideways:
     both quarter turns are tried and the one Tesseract reads best wins. A page that reads
     poorly is also tried upside down. (Tesseract's own orientation detection was tried first
     and proved unreliable on photos.)
  4. Sharpness: the variance of the Laplacian. The Laplacian highlights edges; a sharp photo of
     text has many strong edges, so a high variance. A blurry one has weak edges, a low variance.
     Measured on a copy resized to a fixed width, so photos of any resolution compare fairly.
  5. OCR with word positions (Tesseract's image_to_data), turned into the same PageText the
     text-layer backend produces, so rules.py works unchanged.

Readability (Build Plan finding 10) is decided in plain code from the sharpness score and the
OCR confidence, never by a model. The thresholds are tuned on the synthetic set; see
docs/results.md for how they were chosen.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import pymupdf
import pytesseract
from PIL import Image, ImageOps

from lintel.verification.contract import CheckResult, DocumentClass, Source
from lintel.verification.rules import PageText, Word, analyze_pages
from lintel.verification.text_layer import MAX_PAGES

# --- Tunable thresholds ---
# Tuned on the development set (seed 2026), never on the test set. On 358 bright dev photo
# pages: readable pages score 13.9+ for sharpness (one outlier at 1.2), deliberately blurred ones
# 1.4-7.1, so 10 sits in the gap (1 error). Paper brightness: readable photos 217+, deliberately
# dark ones 24-53, so 120 sits in the middle. Confidence is a last safeguard only: blurry pages
# are already caught by sharpness, and some readable pages read at a mean confidence of ~53.
BLUR_THRESHOLD = 10.0  # Laplacian variance below this = too blurry to read
DARK_THRESHOLD = 120.0  # brightness of the brightest 10% (0-255) below this = too dark
CONFIDENCE_THRESHOLD = 40.0  # mean Tesseract word confidence (0-100) below this = unreadable
MIN_WORDS_FOR_TEXT = 5  # fewer words than this = the page has no text (blank, or not a document)
BLANK_TEXTURE_THRESHOLD = 6.5  # page texture (see page_texture) below this = blank page

# Tesseract settings. psm 3 = find the page layout automatically. The standard (global)
# thresholding is clean on scans and evenly lit photos. Adaptive thresholding copes with a shadow
# across part of the page (in testing, 156 words read instead of 9) but reads more junk
# elsewhere, so it's only used as a retry for pages that read poorly.
TESSERACT_CONFIG = "--psm 3"
TESSERACT_CONFIG_ADAPTIVE = "--psm 3 -c thresholding_method=1"
RETRY_BELOW_CONFIDENT_WORDS = 40  # retry with adaptive thresholding below this many words
JUNK_CONFIDENCE = 30.0  # words Tesseract scores below this are dropped as noise
DESKEW_ABOVE_SLOPE = 0.012  # about 0.7 degrees; tilt above this gets a levelled second read

SHARPNESS_WIDTH = 1000  # resize to this width before measuring sharpness
OCR_MAX_SIDE = 2200  # downscale bigger images before OCR (speed; text stays legible)
PDF_RENDER_DPI = 200


@dataclass
class PageImage:
    position: int
    image: np.ndarray  # greyscale


@dataclass
class PageReading:
    """What the OCR step learned about one page."""

    text: PageText
    blur_score: float
    brightness: float  # brightness of the brightest 10% of the page (the paper), 0-255
    mean_confidence: float
    is_blank: bool
    rotated_by: int

    @property
    def has_text(self) -> bool:
        return len(self.text.words) >= MIN_WORDS_FOR_TEXT

    @property
    def readable(self) -> bool:
        """
        Unreadable means: too blurry, too dark, or text found but read with low confidence.
        A sharp, well-lit page with no text (blank paper, a photo of something else) is NOT
        unreadable; it's simply not an NOA, and gets that warning instead.
        """
        if self.is_blank:
            return True
        too_blurry = self.blur_score < BLUR_THRESHOLD
        too_dark = self.brightness < DARK_THRESHOLD
        poorly_read = self.has_text and self.mean_confidence < CONFIDENCE_THRESHOLD
        return not (too_blurry or too_dark or poorly_read)


# ---------------------------------------------------------------------------
# 1. Loading pages
# ---------------------------------------------------------------------------


def load_page_images(files: list[Path]) -> list[PageImage]:
    """Every page of every file, in order, as greyscale images."""
    pages: list[PageImage] = []
    for file_path in files:
        if file_path.suffix.lower() == ".pdf":
            with pymupdf.open(file_path) as document:
                if document.needs_pass:
                    raise ValueError("The PDF is password-protected.")
                for page in document:
                    pixmap = page.get_pixmap(dpi=PDF_RENDER_DPI, colorspace=pymupdf.csGRAY)
                    image = np.frombuffer(pixmap.samples, np.uint8).reshape(
                        pixmap.height, pixmap.width
                    )
                    pages.append(PageImage(len(pages) + 1, image.copy()))
        else:
            with Image.open(file_path) as opened:
                upright = ImageOps.exif_transpose(opened)  # apply the phone's rotation tag
                pages.append(PageImage(len(pages) + 1, np.array(upright.convert("L"))))

        if len(pages) > MAX_PAGES:
            raise ValueError(f"More than {MAX_PAGES} pages uploaded.")
    return pages


# ---------------------------------------------------------------------------
# 2-4. Blank check, rotation, sharpness
# ---------------------------------------------------------------------------


def page_texture(image: np.ndarray) -> float:
    """
    How much fine detail the page has, ignoring lighting.

    Shrink the page (which averages away scan noise), subtract a heavily blurred copy (which is
    just the lighting: gradients, shadows), and measure what's left. Text leaves a lot (15-22 on
    the synthetic set); blank paper leaves almost nothing (4-6, mostly the stamp).
    """
    small = cv2.resize(
        image, (400, int(400 * image.shape[0] / image.shape[1])), interpolation=cv2.INTER_AREA
    ).astype(np.float32)
    lighting = cv2.GaussianBlur(small, (0, 0), 15)
    return float((small - lighting).std())


def is_blank(image: np.ndarray) -> bool:
    """Bright paper with almost no detail. (A dark photo also has little detail, but that's
    "too dark", not blank, so brightness is checked too.)"""
    return (
        page_texture(image) < BLANK_TEXTURE_THRESHOLD and paper_brightness(image) >= DARK_THRESHOLD
    )


def sharpness(image: np.ndarray) -> float:
    """Variance of the Laplacian on a fixed-width copy. Higher = sharper."""
    height, width = image.shape[:2]
    resized = cv2.resize(image, (SHARPNESS_WIDTH, int(SHARPNESS_WIDTH * height / width)))
    return float(cv2.Laplacian(resized, cv2.CV_64F).var())


def even_out_lighting(image: np.ndarray) -> np.ndarray:
    """
    Remove shadows and uneven light before OCR.

    Estimate what the bare paper looks like everywhere (widen bright areas to erase the thin dark
    text, then smooth), and divide the page by it. Paper becomes evenly white and text stays
    dark, so one brightness cut-off works across the whole page. Only used for OCR: sharpness and
    brightness are measured on the original, so a dark photo is still reported as too dark.
    """
    paper = cv2.dilate(image, np.ones((9, 9), np.uint8))
    paper = cv2.medianBlur(paper, 31)
    return cv2.divide(image, paper, scale=255)


def paper_brightness(image: np.ndarray) -> float:
    """How bright the paper is: the 90th percentile of brightness (the page is the brightest
    thing in a photo). A photo taken in a dark room scores low."""
    return float(np.percentile(image, 90))


def estimate_slope(data: dict) -> float:
    """
    How tilted the text lines are, from Tesseract's own line grouping.

    For every line with at least three words spread over a reasonable width, fit a straight line
    through the word centres (least squares) and keep its slope. The median over all lines is
    robust to a few odd ones.
    """
    lines: dict[tuple[int, int, int], list[tuple[float, float]]] = {}
    for i, text in enumerate(data["text"]):
        if not text.strip() or float(data["conf"][i]) < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        center_x = data["left"][i] + data["width"][i] / 2
        center_y = data["top"][i] + data["height"][i] / 2
        lines.setdefault(key, []).append((center_x, center_y))

    slopes = []
    for points in lines.values():
        if len(points) < 3:
            continue
        xs = np.array([p[0] for p in points])
        ys = np.array([p[1] for p in points])
        if xs.max() - xs.min() < 150:  # too short to measure a tilt reliably
            continue
        slope = np.polyfit(xs, ys, 1)[0]
        if abs(slope) < 0.2:  # ignore nonsense (more than ~11 degrees)
            slopes.append(slope)
    return float(np.median(slopes)) if slopes else 0.0


# ---------------------------------------------------------------------------
# 5. Finding the page in a photo
# ---------------------------------------------------------------------------


def _order_corners(points: np.ndarray) -> np.ndarray:
    """Sort four corners as top-left, top-right, bottom-right, bottom-left."""
    points = points.reshape(4, 2).astype(np.float32)
    sums = points.sum(axis=1)  # x + y: smallest at top-left, largest at bottom-right
    diffs = np.diff(points, axis=1).ravel()  # y - x: smallest at top-right, largest at bottom-left
    return np.float32(
        [
            points[sums.argmin()],
            points[diffs.argmin()],
            points[sums.argmax()],
            points[diffs.argmax()],
        ]
    )


def _page_outline(small: np.ndarray) -> np.ndarray | None:
    """
    The four corners of the sheet of paper in a (small, blurred) photo, or None.

    Two ways of finding it, tried in order:
      1. Edges: the border between paper and table is a sharp line even where a shadow falls,
         while a shadow's own edge is soft. Canny finds sharp edges; the largest closed shape
         with four corners is the page.
      2. Brightness: the paper is brighter than the table (Otsu picks the cut-off). This fails
         when a shadow darkens part of the page, which is why edges go first.
    A candidate is kept only if it covers a sensible share of the photo and has a page-like
    shape (a Letter page is 1.29 times longer than wide).
    """
    image_area = small.shape[0] * small.shape[1]

    edges = cv2.dilate(cv2.Canny(small, 50, 150), np.ones((3, 3), np.uint8))
    _, bright = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))

    for mask, mode in ((edges, cv2.RETR_LIST), (bright, cv2.RETR_EXTERNAL)):
        contours, _ = cv2.findContours(mask, mode, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
            share = cv2.contourArea(contour) / image_area
            if not 0.25 < share < 0.97:
                continue
            corners = cv2.approxPolyDP(contour, 0.02 * cv2.arcLength(contour, True), True)
            if len(corners) != 4:
                continue
            ordered = _order_corners(corners)
            width = max(
                np.linalg.norm(ordered[1] - ordered[0]), np.linalg.norm(ordered[2] - ordered[3])
            )
            height = max(
                np.linalg.norm(ordered[3] - ordered[0]), np.linalg.norm(ordered[2] - ordered[1])
            )
            ratio = max(width, height) / max(1.0, min(width, height))
            if 1.1 <= ratio <= 1.6:
                return ordered
    return None


def flatten_page(image: np.ndarray) -> np.ndarray:
    """
    Find the sheet of paper in a photo and flatten it, like a scanner app does.

    Cutting the page out removes the table around it (which OCR would otherwise read as junk),
    and stretching its corners to a rectangle undoes the perspective and most of the tilt. If no
    page outline is found (a scan, where the page already fills the image), the image is
    returned unchanged.
    """
    height, width = image.shape[:2]
    scale = 800 / max(height, width)
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (5, 5), 0)

    outline = _page_outline(small)
    if outline is None:
        return image

    corners = outline / scale  # back to full-size coordinates
    top_left, top_right, bottom_right, bottom_left = corners
    out_width = int(
        max(np.linalg.norm(top_right - top_left), np.linalg.norm(bottom_right - bottom_left))
    )
    out_height = int(
        max(np.linalg.norm(bottom_left - top_left), np.linalg.norm(bottom_right - top_right))
    )
    target = np.float32([[0, 0], [out_width, 0], [out_width, out_height], [0, out_height]])
    matrix = cv2.getPerspectiveTransform(np.float32(corners), target)
    return cv2.warpPerspective(image, matrix, (out_width, out_height))


# ---------------------------------------------------------------------------
# 6. OCR
# ---------------------------------------------------------------------------


def _rotate_by(image: np.ndarray, degrees: float) -> np.ndarray:
    """Rotate counter-clockwise by `degrees`, filling the corners with white."""
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), degrees, 1.0)
    return cv2.warpAffine(image, matrix, (width, height), borderValue=255)


def quick_read_score(image: np.ndarray) -> int:
    """How many real-looking words Tesseract reads confidently on a small copy of the page.
    Text the right way up scores high; text turned the wrong way reads as low-confidence junk."""
    scale = 1000 / max(image.shape[:2])
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    data = pytesseract.image_to_data(
        small, output_type=pytesseract.Output.DICT, config=TESSERACT_CONFIG
    )
    return sum(
        1
        for text, confidence in zip(data["text"], data["conf"], strict=True)
        if len(text.strip()) >= 3 and text.strip().isalpha() and float(confidence) >= 70
    )


def ocr_page(position: int, image: np.ndarray, config: str) -> tuple[PageText, float, int]:
    """
    Tesseract with word boxes. Returns the PageText, the mean confidence of the kept words, and
    how many words were read confidently.

    Words Tesseract itself scores below JUNK_CONFIDENCE are dropped: they're almost always noise
    (paper texture, a table edge, the stamp) read as letters.
    """
    data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT, config=config)
    words: list[Word] = []
    confidences: list[float] = []
    lines: dict[tuple[int, int, int], list[str]] = {}

    for i, text in enumerate(data["text"]):
        text = text.strip()
        confidence = float(data["conf"][i])
        if not text or confidence < JUNK_CONFIDENCE:
            continue
        left, top = data["left"][i], data["top"][i]
        words.append(Word(text, left, top, left + data["width"][i], top + data["height"][i]))
        confidences.append(confidence)
        line_key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(line_key, []).append(text)

    page_text = PageText(
        position=position,
        words=words,
        lines=[" ".join(line_words) for line_words in lines.values()],
        width=float(image.shape[1]),
        height=float(image.shape[0]),
        slope=estimate_slope(data),
    )
    mean_confidence = float(np.mean(confidences)) if confidences else 0.0
    confident_words = sum(1 for c in confidences if c >= 60)
    return page_text, mean_confidence, confident_words


def read_page(page: PageImage) -> PageReading:
    image = page.image
    longest = max(image.shape[:2])
    if longest > OCR_MAX_SIDE:
        scale = OCR_MAX_SIDE / longest
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    image = flatten_page(image)

    # Blank paper: skip OCR. Checked after flattening, so the table around a photographed blank
    # page doesn't count as detail.
    if is_blank(image):
        empty = PageText(page.position, [], [], float(image.shape[1]), float(image.shape[0]))
        return PageReading(
            empty, sharpness(image), paper_brightness(image), 0.0, is_blank=True, rotated_by=0
        )

    # Sideways? Pages are portrait, so a landscape image means the photo was taken sideways.
    # Try both quarter turns and keep the one Tesseract reads best.
    rotated_by = 0
    if image.shape[1] > image.shape[0] * 1.1:
        clockwise = cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
        counter = cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
        if quick_read_score(clockwise) >= quick_read_score(counter):
            image, rotated_by = clockwise, 90
        else:
            image, rotated_by = counter, 270

    blur_score = sharpness(image)
    brightness = paper_brightness(image)
    image = even_out_lighting(image)  # for OCR only, after the readability measurements

    # Standard thresholding first. If the page reads poorly, it may be upside down or have a
    # shadow across it: try those too, and keep whichever read the most words confidently.
    best = ocr_page(page.position, image, TESSERACT_CONFIG)

    # Still tilted (the page outline wasn't found, so it wasn't flattened)? Rotate the page
    # level using the slope the text lines showed, read it again, keep the better reading.
    tilt = best[0].slope
    if abs(tilt) > DESKEW_ABOVE_SLOPE:
        levelled = _rotate_by(image, np.degrees(np.arctan(tilt)))
        second = ocr_page(page.position, levelled, TESSERACT_CONFIG)
        if second[2] > best[2]:
            image, best = levelled, second

    if best[2] < RETRY_BELOW_CONFIDENT_WORDS:
        upside_down = cv2.rotate(image, cv2.ROTATE_180)
        attempts = [
            (ocr_page(page.position, upside_down, TESSERACT_CONFIG), 180),
            (ocr_page(page.position, image, TESSERACT_CONFIG_ADAPTIVE), 0),
        ]
        for attempt, extra_turn in attempts:
            if attempt[2] > best[2]:
                best = attempt
                rotated_by = (rotated_by + extra_turn) % 360
    page_text, mean_confidence, _ = best

    return PageReading(page_text, blur_score, brightness, mean_confidence, False, rotated_by)


# ---------------------------------------------------------------------------
# The backend
# ---------------------------------------------------------------------------


class OcrVerifier:
    name = "ocr_rules"

    def __init__(self, max_parallel_pages: int = 4):
        self.max_parallel_pages = max_parallel_pages

    def check(self, files: list[Path]) -> CheckResult:
        pages = load_page_images(files)

        # Pages are independent, and Tesseract runs as a separate program, so several pages can
        # be read at the same time.
        with ThreadPoolExecutor(max_workers=self.max_parallel_pages) as pool:
            readings = list(pool.map(read_page, pages))

        findings = analyze_pages([reading.text for reading in readings])
        readable = all(reading.readable for reading in readings)
        document_class = findings.document_class
        looks_like = findings.looks_like

        # Not recognised as an NOA: was it blank, or just too poor to read?
        if document_class in (DocumentClass.OTHER, DocumentClass.OTHER_CRA):
            if not readable and looks_like is None:
                # We couldn't read it, so we can't say what it is: ask for a retake.
                document_class = DocumentClass.UNREADABLE
            elif not any(reading.has_text for reading in readings):
                document_class, looks_like = DocumentClass.OTHER, "blank page or non-document"

        return CheckResult(
            backend=self.name,
            source=Source.OCR_RULES,
            document_class=document_class,
            looks_like=looks_like,
            tax_year=findings.tax_year,
            body_tax_year=findings.body_tax_year,
            page_years=findings.page_years,
            page_count=findings.page_count,
            noa_pages=findings.noa_pages,
            complete=findings.complete,
            readable=readable,
            page_blur_scores=[round(reading.blur_score, 1) for reading in readings],
        )

    def describe(self) -> dict:
        return {
            "backend": self.name,
            "tesseract": str(pytesseract.get_tesseract_version()),
            "blur_threshold": BLUR_THRESHOLD,
            "dark_threshold": DARK_THRESHOLD,
            "confidence_threshold": CONFIDENCE_THRESHOLD,
            "tesseract_config": TESSERACT_CONFIG,
            "tesseract_retry_config": TESSERACT_CONFIG_ADAPTIVE,
        }
