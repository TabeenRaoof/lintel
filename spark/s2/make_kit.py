"""
Builds the folder for Spark session 2 (decision 70):

  - check/: page 1 of every document in the synthetic test set and the printed-photo set, exactly
    as the app sends it to a model, for ask.py and load.py (part A of the runbook), and page 1's
    text as the app's rules read it on this Mac, for second.py (A3, optional);
  - app/ and demo/: the app's code, its built web pages, its pinned Python packages and the two
    demo packs, to run the app on the Spark (part B, only with the organizer's OK).

    (cd frontend && npm run build)              # the web pages, if the front end changed
    uv run python spark/s2/make_kit.py          # -> data/spark-s2/lintel-s2/

Only synthetic documents stamped SPECIMEN (guardrails 3 and 4): data/test (seed 7331, the set
every model so far was scored on) and Tabeen's photos of the printed print pack. Each page is
encoded again from its pixels, so no photo metadata (location, camera) goes with it. data/ is
gitignored, so the kit is never committed. The app's code holds no secrets (guardrail 7).
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytesseract

from lintel.evaluation.manifest import Dataset, load_manifest, resolve_files
from lintel.verification import ocr
from lintel.verification.text_layer import MIN_WORDS_FOR_TEXT_LAYER, read_pdf_pages
from lintel.verification.vlm import CHAT_SETTINGS, IMAGE_MAX_SIDE, PROMPT, first_page_as_jpeg

HERE = Path(__file__).parent
SCRIPTS = [
    "RUNBOOK.md",
    "common.py",
    "ask.py",
    "load.py",
    "second.py",
    "setup_app.sh",
    "run_app.sh",
    "paths.sh",
]
REPO = HERE.parents[1]
DEMOS = {"pack": Path("data/demo"), "photos": Path("data/demo-photos")}
SETS = {"test": Path("data/test/manifest.jsonl"), "print": Path("data/print/manifest.jsonl")}


# For second.py: the image prompt's questions, asked about page 1's text (decision 71, optional).
TEXT_PROMPT = """You check documents uploaded to a Canadian housing application portal.
Below is the text of page 1 of an upload, read by text recognition, so it may have errors.
Answer in JSON with these fields:
- document_class: "noa" for a Notice of Assessment for income tax, "reassessment" for a Notice of
  Reassessment, "other_cra" for any other tax-agency document (a T4 slip, a T1 return, a GST/HST
  or Canada child benefit notice), "other" for anything else, "unreadable" if the text is too
  garbled to tell.
- looks_like: if it is not an NOA or reassessment, a short name for what it is; otherwise null.
- tax_year: the year printed next to the label "Tax year", as a number, or null. Not the "Date
  issued" year, and not any other year on the page.
- confidence: how sure you are, from 0 to 1.

Page text:
<<<
{text}
>>>
/no_think"""
TEXT_MAX_CHARS = 6000  # about 1,500 tokens, well inside the 4,096-token context of each request

# The word "specimen" exists only on synthetic pages: the stamp, "Specimen notice" where a real
# notice prints its form code, "Specimen slip", "Commissioner of Revenue (Specimen)". A real upload
# never carries it, so it's taken out of the text before a text model reads it; otherwise the
# result would depend on something production never sends. Also OCR's broken forms of it
# ("pecimen", "Speci", a stray quote or bracket around it).
SPECIMEN_WORD = re.compile(r"[‘'(]*\b(?:s?pecimen|speci)\b[)’']*", re.IGNORECASE)


def without_specimen(text: str) -> str:
    lines = (" ".join(SPECIMEN_WORD.sub(" ", line).split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def page_one_text(files: list[Path]) -> str:
    """Page 1's text as the rules read it: the PDF's own text if it has enough, else Tesseract."""
    first = files[0]
    if first.suffix.lower() == ".pdf":
        pages = read_pdf_pages(first)
        if sum(len(page.words) for page in pages) >= MIN_WORDS_FOR_TEXT_LAYER:
            return "\n".join(pages[0].lines)
    page = ocr.load_page_images([first])[0]
    return "\n".join(ocr.read_page(page).text.lines)


def write_texts(items: list[tuple[str, list[Path]]], check: Path) -> None:
    """check/texts.jsonl and check/second.json, for second.py."""
    with ThreadPoolExecutor(max_workers=4) as pool:  # Tesseract runs as separate programs
        texts = list(pool.map(page_one_text, [files for _, files in items]))
    cleaned = [without_specimen(text) for text in texts]
    rows = [
        {"id": item_id, "text": text[:TEXT_MAX_CHARS], "cut": len(text) > TEXT_MAX_CHARS}
        for (item_id, _), text in zip(items, cleaned, strict=True)
    ]
    (check / "texts.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    tesseract = str(pytesseract.get_tesseract_version())
    second = {
        "prompt": TEXT_PROMPT,
        "request": {**CHAT_SETTINGS, "think": False},
        "text_source": f"page 1 as the rules read it on the Mac: text layer, else Tesseract "
        f"{tesseract}",
        "tesseract": tesseract,
        "max_chars": TEXT_MAX_CHARS,
        "specimen_removed_from": sum(a != b for a, b in zip(texts, cleaned, strict=True)),
    }
    (check / "second.json").write_text(json.dumps(second, indent=2))


def build(sets: dict[str, Path], out: Path) -> int:
    if out.exists():
        shutil.rmtree(out)
    check = out / "check"
    (check / "images").mkdir(parents=True)
    rows, files_by_id = [], []
    for name, manifest in sets.items():
        for item in load_manifest(manifest):
            if item.dataset == Dataset.REAL:
                raise ValueError("Real documents never go to the Spark (guardrail 3).")
            files = resolve_files(item, manifest)
            files_by_id.append((item.id, files))
            jpeg = first_page_as_jpeg(files, IMAGE_MAX_SIDE)
            image = f"images/{item.id}.jpg"
            (check / image).write_bytes(jpeg)
            rows.append(
                {
                    "id": item.id,
                    "set": name,
                    "image": image,
                    "sha256": hashlib.sha256(jpeg).hexdigest(),
                    "true_class": item.true_class.value,
                    "true_year": item.true_year,
                    "true_readable": item.true_readable,
                }
            )
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Two documents share an id.")
    (check / "requests.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    (check / "request.json").write_text(json.dumps({"prompt": PROMPT, **CHAT_SETTINGS}, indent=2))
    write_texts(files_by_id, check)
    for name in SCRIPTS:
        shutil.copy2(HERE / name, out / name)
    (out / "results").mkdir()
    add_app(out)
    return len(rows)


def add_app(out: Path) -> None:
    """The app as it runs on the Mac: code, built web pages, exact package versions, demo packs."""
    dist = REPO / "frontend" / "dist"
    if not (dist / "index.html").exists():
        raise FileNotFoundError("No built front end: run (cd frontend && npm run build) first.")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(REPO / "src" / "lintel", out / "app" / "src" / "lintel", ignore=ignore)
    shutil.copytree(dist, out / "app" / "frontend" / "dist")
    requirements = subprocess.run(
        ["uv", "export", "--no-dev", "--no-hashes", "--no-emit-project", "--frozen"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    (out / "app" / "requirements.txt").write_text(requirements)
    for name, folder in DEMOS.items():
        if folder.exists():
            shutil.copytree(folder, out / "demo" / name)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="spark/s2/make_kit.py")
    parser.add_argument("--out", type=Path, default=Path("data/spark-s2/lintel-s2"))
    args = parser.parse_args(argv)
    count = build(SETS, args.out)
    size = sum(path.stat().st_size for path in args.out.rglob("*") if path.is_file())
    print(f"{count} pages in {args.out} ({size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
