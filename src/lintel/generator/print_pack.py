"""
The print pack: synthetic documents for Tabeen to print and photograph with his own phone, so the
checks meet a real camera, real paper and real light without any real NOA (guardrail 1).

    uv run python -m lintel.generator.print_pack build --out data/print
    # print data/print/print-pack.pdf, photograph it, put each document's photos in
    # data/print/photos/P01/, P02/, ... (runbook section 7), then:
    uv run python -m lintel.generator.print_pack manifest data/print

    # batch 2, the honest test (decision 57): its own documents and seed, in data/print-2
    uv run python -m lintel.generator.print_pack build --batch 2
    uv run python -m lintel.generator.print_pack manifest data/print-2

Every page carries the SPECIMEN stamp like everything the generator makes, plus a small
"Print pack P07" label in the bottom margin so printed pages can be sorted. The true answer for
each document is written to pack.json when the pack is built, so the manifest matches what was
printed whatever day the photos are taken. data/ is gitignored (guardrail 4).

A photo folder may be named after a document with a label, e.g. "P07-dark", to photograph the
same pages again under other conditions. A label containing "unreadable" marks a photo taken
badly on purpose. The photo count must match the printed pages, so the true answer stays exact.
"""

import argparse
import json
import random
import re
import tempfile
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import pymupdf
from PIL import ExifTags, Image

from lintel.app.services import application_date_now
from lintel.evaluation.manifest import (
    PHOTO_SUFFIXES,
    Dataset,
    InputType,
    ManifestItem,
    should_pass,
)
from lintel.generator import negatives
from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.noa import NoaSpec, build_noa
from lintel.generator.stamp import PAGE_WIDTH, save_pdf
from lintel.verification.contract import applicant_issues
from lintel.verification.decide import verify_document
from lintel.verification.pipeline import RulesVerifier
from lintel.verification.year_rule import required_slots

SEED = 31  # fixed, so the pack is the same every time for the same application date

# (kind, pages drawn, slot). 16 documents, 36 printed pages: mostly NOAs, because false
# rejections are the primary metric and photos are where the rules are weakest, plus the hard
# negatives that matter most.
PLAN = [
    ("noa", 2, "A"),
    ("noa", 3, "B"),
    ("reassessment", 2, "A"),
    ("noa", 4, "B"),
    ("noa", 3, "A"),
    ("noa", 2, "B"),
    ("reassessment", 3, "B"),
    ("noa", 2, "A"),
    ("noa", 4, "A"),
    ("reassessment", 3, "A"),
    ("noa", 2, "B"),
    ("wrong_year", 2, "A"),
    ("page1_only", 3, "B"),  # three pages drawn, only page 1 printed
    ("t4", 1, "A"),
    ("agency_letter", 1, "A"),
    ("gst_noa_trap", 1, "B"),
]

# Batch 2 (decision 57): the honest test of the photo reading, printed and photographed after the
# fixes made on batch 1, and scored before anyone looks at it. 20 documents, 15 of them notices
# (Tabeen, Nov 3), 45 printed pages, a new seed. Same hard negatives as batch 1.
SEED_2 = 1104
PLAN_2 = [
    ("noa", 3, "B"),
    ("noa", 2, "A"),
    ("reassessment", 3, "B"),
    ("noa", 4, "A"),
    ("noa", 2, "B"),
    ("reassessment", 2, "A"),
    ("noa", 3, "A"),
    ("noa", 3, "B"),
    ("reassessment", 3, "A"),
    ("noa", 2, "A"),
    ("noa", 3, "B"),
    ("reassessment", 2, "B"),
    ("noa", 2, "B"),
    ("noa", 2, "A"),
    ("reassessment", 3, "B"),
    ("wrong_year", 2, "B"),
    ("page1_only", 4, "A"),  # four pages drawn, only page 1 printed
    ("t4", 1, "B"),
    ("agency_letter", 1, "B"),
    ("gst_noa_trap", 1, "A"),
]
BATCHES = {1: (PLAN, SEED), 2: (PLAN_2, SEED_2)}


def id_prefix(batch: int) -> str:
    """Manifest ids: "print-..." for batch 1 (as before), "print2-..." for batch 2."""
    return "print" if batch == 1 else f"print{batch}"


# The same kind names as the synthetic test set, so reports line up (metrics.item_kind).
ID_KIND = {"noa": "positive", "reassessment": "positive"}

HEIC_SUFFIXES = {".heic", ".heif"}
FOLDER_NAME = re.compile(r"(P\d{2})(?:[-_ ](.+))?", re.IGNORECASE)


@dataclass
class PackDocument:
    id: str  # "P07", printed on every page
    what: str  # for the README
    kind: str
    dataset: str
    true_class: str
    true_year: int | None
    true_complete: bool
    accepted_years: list[int]
    pages: int  # printed pages, so photos expected
    tags: list[str]


def _label(document: pymupdf.Document, doc_id: str, batch: int = 1) -> None:
    """A small grey label in the bottom margin, clear of the content and of printers' edges."""
    text = f"Print pack {doc_id}" if batch == 1 else f"Print pack {batch}, {doc_id}"
    x = PAGE_WIDTH - 40 - pymupdf.get_text_length(text, fontname="helv", fontsize=7)
    for page in document:
        page.insert_text((x, 770), text, fontsize=7, fontname="helv", color=(0.4, 0.4, 0.4))


def _draw(kind, pages, slot, application_year, rng, fake) -> tuple[pymupdf.Document, dict]:
    """One document and its true answer (without id and pages)."""
    person = make_person(fake, rng, year_like_street_number=rng.random() < 0.3)
    accepted = sorted(slot.accepted_years)
    truth = {"true_year": None, "true_complete": True, "tags": []}

    if kind in ("noa", "reassessment", "wrong_year", "page1_only"):
        year = slot.preferred_year
        if kind == "wrong_year":
            year = rng.choice([y for y in range(2019, slot.preferred_year) if y not in accepted])
        drop = list(range(2, pages + 1)) if kind == "page1_only" else []
        spec = NoaSpec(
            tax_year=year,
            person=person,
            reassessment=kind == "reassessment",
            page_count=pages,
            drop_pages=drop,
        )
        document = build_noa(spec, rng)
        name = "Notice of Reassessment" if kind == "reassessment" else "NOA"
        what = {
            "wrong_year": f"{year} NOA (wrong year), {pages} pages",
            "page1_only": f"{year} NOA, page 1 of {pages} only",
        }.get(kind, f"{year} {name}, {pages} pages")
        truth.update(
            true_class="reassessment" if kind == "reassessment" else "noa",
            true_year=year,
            true_complete=kind != "page1_only",
            tags=spec.tags + ([kind] if kind in ("wrong_year", "page1_only") else []),
        )
    elif kind == "t4":
        document = negatives.build_t4(rng, person, slot.preferred_year, fake)
        what = f"T4 slip for {slot.preferred_year}"
        truth.update(true_class="other_cra", tags=["t4"])
    elif kind == "agency_letter":
        document = negatives.build_agency_letter(rng, person, application_year, fake)
        what = "Housing-office letter asking for the NOA"
        truth.update(true_class="other", tags=["agency_letter"])
    else:
        document = negatives.build_gst_noa_trap(rng, person)
        what = 'GST/HST credit "Notice of assessment" (not an income-tax NOA)'
        truth.update(true_class="other_cra", tags=["gst_noa_trap"])

    dataset = Dataset.SYNTHETIC_POSITIVE if kind in ID_KIND else Dataset.HARD_NEGATIVE
    return document, {
        "what": what,
        "kind": kind,
        "dataset": str(dataset),
        "accepted_years": accepted,
        **truth,
    }


def build_pack(out_dir: Path, application_date: date, batch: int = 1) -> list[PackDocument]:
    """
    Write print-pack.pdf (every document, in order, ready to print), pack.json (the true
    answers) and an empty photo folder per document. Returns the documents.
    """
    plan, seed = BATCHES[batch]
    rng, fake = random.Random(seed), make_faker(seed)
    slots = {slot.slot: slot for slot in required_slots(application_date)}
    out_dir.mkdir(parents=True, exist_ok=True)
    combined = pymupdf.open()
    pack: list[PackDocument] = []

    for number, (kind, pages, slot_name) in enumerate(plan, start=1):
        doc_id = f"P{number:02d}"
        document, truth = _draw(kind, pages, slots[slot_name], application_date.year, rng, fake)
        _label(document, doc_id, batch)
        pack.append(PackDocument(id=doc_id, pages=document.page_count, **truth))
        combined.insert_pdf(document)
        (out_dir / "photos" / doc_id).mkdir(parents=True, exist_ok=True)

    save_pdf(combined, out_dir / "print-pack.pdf")  # refuses an unstamped page
    record = {
        "batch": batch,
        "application_date": application_date.isoformat(),
        "seed": seed,
        "documents": [asdict(document) for document in pack],
    }
    (out_dir / "pack.json").write_text(json.dumps(record, indent=2) + "\n")
    return pack


def check_clean(out_dir: Path, pack: list[PackDocument]) -> list[str]:
    """
    Check each document as a clean PDF, before any camera is involved, and return README
    lines. If every clean PDF gets its expected result, an error on the photos comes from the
    camera, the paper or the light.
    """
    verifier = RulesVerifier()
    lines = [
        "| Document | What it is | Pages | Accepted years | Should get | Clean PDF got |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    start = 0
    with pymupdf.open(out_dir / "print-pack.pdf") as combined, tempfile.TemporaryDirectory() as tmp:
        for document in pack:
            path = Path(tmp) / f"{document.id}.pdf"
            single = pymupdf.open()
            single.insert_pdf(combined, from_page=start, to_page=start + document.pages - 1)
            save_pdf(single, path)
            start += document.pages

            result = verify_document(verifier, [path], set(document.accepted_years))
            got = [str(issue) for issue in applicant_issues(result)]
            expected_pass = should_pass(_manifest_item(document, [path.name], None))
            mark = "✓" if (not got) == expected_pass else "✗ DIFFERENT"
            years = ", ".join(map(str, document.accepted_years))
            lines.append(
                f"| {document.id} | {document.what} | {document.pages} | {years} "
                f"| {'no warning' if expected_pass else 'a warning'} "
                f"| {', '.join(got) or 'no warning'} {mark} |"
            )
    return lines


def _manifest_item(
    document: PackDocument, files: list[str], label: str | None, batch: int = 1
) -> ManifestItem:
    kind = ID_KIND.get(document.kind, document.kind).replace("_", "-")
    take = f"_{re.sub(r'[^A-Za-z0-9]+', '_', label)}" if label else ""
    unreadable = bool(label) and "unreadable" in label.lower()
    return ManifestItem(
        id=f"{id_prefix(batch)}-{kind}-{document.id}{take}",
        files=files,
        dataset=Dataset(document.dataset),
        input_type=InputType.PHOTO,
        true_class=document.true_class,
        true_year=document.true_year,
        true_complete=document.true_complete,
        true_readable=not unreadable,
        accepted_years=document.accepted_years,
        tags=[
            *document.tags,
            "printed_photo",
            f"print_batch:{batch}",
            *([f"take:{label}"] if label else []),
        ],
    )


def _has_location(photo: Path) -> bool:
    with Image.open(photo) as image:
        return bool(image.getexif().get_ifd(ExifTags.IFD.GPSInfo))


def photo_manifest(pack_dir: Path) -> tuple[list[dict], list[str]]:
    """
    Manifest rows for the photos in pack_dir/photos/<document id>[-label]/, in file-name order
    (a phone numbers its photos in the order taken). Returns (rows, ids of documents without
    photos). Raises ValueError for anything that would make the true answer wrong.
    """
    record = json.loads((pack_dir / "pack.json").read_text())
    batch = record.get("batch", 1)  # batch 1's pack.json was written before batches existed
    documents = {d["id"]: PackDocument(**d) for d in record["documents"]}
    rows, problems, photographed = [], [], set()

    for folder in sorted(p for p in (pack_dir / "photos").iterdir() if p.is_dir()):
        match = FOLDER_NAME.fullmatch(folder.name)
        document = documents.get(match[1].upper()) if match else None
        if document is None:
            problems.append(
                f"{folder.name}: name the folder after a document, e.g. P07 or P07-dark"
            )
            continue
        files = sorted(
            (f for f in folder.iterdir() if f.suffix.lower() in PHOTO_SUFFIXES),
            key=lambda f: f.name,
        )
        if any(f.suffix.lower() in HEIC_SUFFIXES for f in folder.iterdir()):
            problems.append(
                f"{folder.name}: HEIC photos; convert them to JPEG "
                f"(sips -s format jpeg IMG_1234.HEIC --out IMG_1234.jpg) or export as JPEG"
            )
            continue
        if not files:
            continue  # an empty folder: not photographed yet
        if len(files) != document.pages:
            problems.append(
                f"{folder.name}: {len(files)} photos for {document.pages} printed pages "
                f"(one photo per page, all pages)"
            )
            continue
        located = [f.name for f in files if _has_location(f)]
        if located:
            problems.append(
                f"{folder.name}: location data in {', '.join(located)}; export again "
                f"without location information (guardrail 2)"
            )
            continue
        relative = [str(f.relative_to(pack_dir)) for f in files]
        rows.append(_manifest_item(document, relative, match[2], batch).model_dump(mode="json"))
        photographed.add(document.id)

    if problems:
        raise ValueError("\n".join(problems))
    return rows, sorted(set(documents) - photographed)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m lintel.generator.print_pack")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="write the PDF to print and the true answers")
    build.add_argument("--batch", type=int, choices=sorted(BATCHES), default=1)
    build.add_argument("--out", type=Path, help="default data/print, or data/print-2 for batch 2")
    build.add_argument(
        "--application-date",
        type=date.fromisoformat,
        default=None,
        help="YYYY-MM-DD; default today in Pacific time, like a new application",
    )
    manifest = commands.add_parser("manifest", help="write manifest.jsonl from the photos")
    manifest.add_argument("pack_dir", type=Path, nargs="?", default=Path("data/print"))
    args = parser.parse_args(argv)

    if args.command == "build":
        application_date = args.application_date or application_date_now()
        args.out = args.out or Path("data/print" if args.batch == 1 else f"data/print-{args.batch}")
        pack = build_pack(args.out, application_date, args.batch)
        table = check_clean(args.out, pack)
        title = "Print pack" if args.batch == 1 else f"Print pack, batch {args.batch}"
        honest = (
            [
                "This batch is the honest test (decision 57): it is scored before anyone looks at "
                "the photos, and it never goes into training.",
                "",
            ]
            if args.batch != 1
            else []
        )
        readme = [
            f"# {title} (synthetic, SPECIMEN-stamped)",
            "",
            *honest,
            f"For an application dated {application_date.isoformat()}. Print `print-pack.pdf` "
            "single-sided at actual size (100%), photograph each document, and put its photos "
            "in `photos/<document>/` (runbook section 7). Each page is labelled with its "
            "document in the bottom-right corner.",
            "",
            *table,
            "",
        ]
        (args.out / "README.md").write_text("\n".join(readme))
        print("\n".join(table))
        different = sum("DIFFERENT" in line for line in table)
        pages = sum(document.pages for document in pack)
        print(
            f"\n{len(pack)} documents, {pages} pages, in {args.out / 'print-pack.pdf'}; "
            f"{different} clean PDFs gave a different result."
        )
    else:
        try:
            rows, missing = photo_manifest(args.pack_dir)
        except ValueError as problems:
            raise SystemExit(f"Nothing written. Fix these first:\n{problems}") from None
        with open(args.pack_dir / "manifest.jsonl", "w", encoding="utf-8") as out:
            for row in rows:
                out.write(json.dumps(row) + "\n")
        print(f"Wrote {len(rows)} uploads to {args.pack_dir / 'manifest.jsonl'}")
        if missing:
            print(f"No photos yet for: {', '.join(missing)}")


if __name__ == "__main__":
    main()
