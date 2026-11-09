"""
The photo demo pack: the demo on real camera photos of printed pages instead of generated ones,
so it shows the rules against the model where they differ. On the print pack's first batch the
rules wrongly warned 7 of the 11 photographed NOAs and Gemma 3 (results.md).

    uv run python -m lintel.generator.photo_demo --out data/demo-photos
    uv run python -m lintel.generator.photo_demo --out data/demo-photos \
        --model gemma4:12b-it-q4_K_M --application-date 2026-11-12

Source: the print pack (data/print; decision 56): synthetic, SPECIMEN-stamped documents that
Tabeen printed and photographed. Its true answers come from the generator (pack.json and
manifest.jsonl), never from a model. Every photo is copied through the same code as an upload
(storage.without_metadata): the same pixels, with no metadata but the rotation tag. data/ is
gitignored (guardrail 4).

The output folder holds:
  batch/      the files one adult would choose at once: the live batch-upload demo
  all/        every photographed document, for one-at-a-time uploads, plus G01 (below)
  README.md   what each file is and what it should get, then, side by side, what the rules and
              the model did: how each sorted the batch, and how each checked every document.

G01 is the one file that isn't a photo: an invoice from an invented company, made by the
generator (SPECIMEN-stamped) and saved as a PDF. It is the document chosen by mistake, to show
that the batch flags what fits nothing in the application and leaves it out (Tabeen, Nov 7). On
stage it stands in for something like a driver's licence, which the generator never makes.

D01 is P02's page 2 photo again under another name, the same photo chosen twice: the batch flags
it as a duplicate and leaves it out (decision 77). Its name puts it first in a file picker.

G02 is a generated Proof of Income Statement (SPECIMEN-stamped PDF, invented layout): the batch
should put it in the adult's optional slot P (decision 78). It isn't in section 2, since slot P
isn't checked.
"""

import argparse
import json
import random
import statistics
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from lintel.app.batch import SlotOption, sort_files
from lintel.app.config import Settings
from lintel.app.services import application_date_now
from lintel.app.storage import detect_type, without_metadata
from lintel.evaluation.backends import make_verifier
from lintel.evaluation.manifest import (
    Dataset,
    InputType,
    ManifestItem,
    load_manifest,
    should_pass,
)
from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.negatives import build_invoice, build_proof_of_income
from lintel.generator.stamp import save_pdf
from lintel.verification.contract import NOA_CLASSES, DocumentClass, applicant_issues
from lintel.verification.decide import verify_document
from lintel.verification.pages import BatchFile, make_page_classifier
from lintel.verification.year_rule import required_slots

# The live batch: two NOAs that fill both slots, plus the wrong documents people upload
# (last year's notice, a T4, the housing office's own letter, the GST/HST look-alike) and a
# document that has nothing to do with the application (G01, chosen by mistake), the same
# photo chosen twice (D01) and a Proof of Income Statement for the optional slot P (G02).
DEFAULT_BATCH = ["P01", "P02", "P12", "P14", "P15", "P16", "G01", "D01", "G02"]
MISTAKE_ID = "G01"
PROOF_ID = "G02"
DUPLICATE_ID = "D01"
DUPLICATE_OF = ("P02", 2)  # the document and page D01 repeats

FILE_STEMS = {
    "noa": "noa-{year}",
    "reassessment": "reassessment-{year}",
    "wrong_year": "noa-{year}-wrong-year",
    "page1_only": "noa-{year}-page-1-only",
    "t4": "t4-slip",
    "agency_letter": "housing-office-letter",
    "gst_noa_trap": "gst-hst-notice",
}
NO_SLOT = {
    "unreadable": "couldn't read",
    "not_noa": "not needed",
    "unmatched": "not needed",  # left out the same way; only the table's tag differs
    "duplicate": "duplicate",
    "year_not_found": "year not found",
    "years_differ": "years differ",
    "wrong_year": "wrong year",
}


@dataclass
class PhotoDocument:
    id: str  # "P01"
    what: str  # "2024 NOA, 2 pages"
    item: ManifestItem  # the true answer
    files: list[Path]  # the cleaned copies in all/, in page order
    repeats: str | None = None  # D01: the document whose page it repeats
    slot: str | None = None  # G02: the optional slot it belongs in


def load_documents(print_dir: Path, out_dir: Path) -> list[PhotoDocument]:
    """Copy every photographed document into out_dir/all, cleaned like an upload."""
    pack = json.loads((print_dir / "pack.json").read_text())
    by_id = {document["id"]: document for document in pack["documents"]}
    (out_dir / "all").mkdir(parents=True, exist_ok=True)
    documents = []
    for item in load_manifest(print_dir / "manifest.jsonl"):
        doc_id = item.id.rsplit("-", 1)[-1]
        info = by_id[doc_id]
        stem = f"{doc_id}-{FILE_STEMS[info['kind']].format(year=info['true_year'])}"
        files = []
        for page, name in enumerate(item.files, start=1):
            target = out_dir / "all" / f"{stem}-p{page}.jpg"
            data = (print_dir / name).read_bytes()
            target.write_bytes(without_metadata(data, detect_type(data[:16])[0])[0])
            files.append(target)
        documents.append(PhotoDocument(doc_id, info["what"], item, files))
    return documents


def mistaken_document(out_dir: Path, accepted_years: list[int]) -> PhotoDocument:
    """G01: a generated invoice, the same one every time (fixed seed), saved to out_dir/all."""
    target = out_dir / "all" / f"{MISTAKE_ID}-invoice.pdf"
    save_pdf(build_invoice(random.Random(1107), make_faker(1107)), target)  # stamped, or refused
    item = ManifestItem(
        id=f"generated-invoice-{MISTAKE_ID}",
        files=[target.name],
        dataset=Dataset.EASY_NEGATIVE,
        input_type=InputType.TEXT_PDF,
        true_class=DocumentClass.OTHER,
        accepted_years=accepted_years,
    )
    return PhotoDocument(MISTAKE_ID, "Invoice, chosen by mistake (generated PDF)", item, [target])


def proof_of_income_document(out_dir: Path, year: int) -> PhotoDocument:
    """G02: a generated Proof of Income Statement for `year` (fixed seed), saved to out_dir/all."""
    rng, fake = random.Random(1109), make_faker(1109)
    target = out_dir / "all" / f"{PROOF_ID}-proof-of-income-{year}.pdf"
    save_pdf(build_proof_of_income(rng, make_person(fake, rng), year), target)
    item = ManifestItem(
        id=f"generated-proof-of-income-{PROOF_ID}",
        files=[target.name],
        dataset=Dataset.EASY_NEGATIVE,
        input_type=InputType.TEXT_PDF,
        true_class=DocumentClass.OTHER_CRA,
        true_year=year,
        accepted_years=[year],
    )
    what = f"Proof of Income Statement for {year} (generated PDF)"
    return PhotoDocument(PROOF_ID, what, item, [target], slot="P")


def duplicate_document(
    documents: list[PhotoDocument], out_dir: Path, of: tuple[str, int]
) -> PhotoDocument | None:
    """D01: a page's photo again, byte for byte, under a name that says nothing. None if the
    print pack doesn't have that page."""
    doc_id, page = of
    source = next((d for d in documents if d.id == doc_id and len(d.files) >= page), None)
    if source is None:
        return None
    target = out_dir / "all" / f"{DUPLICATE_ID}-photo.jpg"
    target.write_bytes(source.files[page - 1].read_bytes())
    what = f"{doc_id}'s page {page} again, chosen twice"
    return PhotoDocument(DUPLICATE_ID, what, source.item, [target], repeats=doc_id)


def slot_options(application_date: date) -> list[SlotOption]:
    """The demo application's slots, with made-up ids for propose_slot(): A and B (1, 2), then
    the optional P and I (3, 4)."""
    noa_slots = [
        SlotOption(
            n,
            slot.slot,
            [slot.preferred_year, *sorted(slot.accepted_years - {slot.preferred_year})],
        )
        for n, slot in enumerate(required_slots(application_date), start=1)
    ]
    return [*noa_slots, SlotOption(3, "P", []), SlotOption(4, "I", [])]


def expected_slot(document: PhotoDocument, options: list[SlotOption]) -> str:
    """Where the batch should put it: the slot for its year, else why not."""
    if document.repeats:
        return NO_SLOT["duplicate"]
    if document.slot:
        return document.slot
    item = document.item
    if item.true_class in NOA_CLASSES:
        for option in options:
            if item.true_year in option.years:
                return option.slot
        return NO_SLOT["wrong_year"]
    return NO_SLOT["not_noa"]


# ---------------------------------------------------------------------------
# 1. The batch: how each page classifier sorted it
# ---------------------------------------------------------------------------


def sort_batch(classifier, documents: list[PhotoDocument], options) -> tuple[dict[str, str], float]:
    """
    Sort the batch exactly as the app does (batch.sort_files: duplicates set aside, every page
    labelled, grouped in plain code, a slot proposed), with the files in the order a file picker
    lists them (by name), and say, for each true document, what happened to it: its slot or why
    not, whether its pages stayed together, and ✓ or ✗.
    """
    chosen = sorted((path, document.id) for document in documents for path in document.files)
    files = [BatchFile(path, is_pdf=path.suffix == ".pdf") for path, _ in chosen]
    owner = [doc_id for _, doc_id in chosen]
    letters = {option.slot_id: option.slot for option in options}

    start = time.perf_counter()
    pages, rows = sort_files(files, [path.name for path, _ in chosen], classifier, options)
    seconds = time.perf_counter() - start
    parts = []  # (true documents in this group, what the batch proposed)
    for row in rows:
        slot_id = row["proposed_slot_id"]
        outcome = letters[slot_id] if slot_id is not None else NO_SLOT[row["reason"]]
        parts.append(([owner[pages[index].file_index] for index in row["pages"]], outcome))

    cells = {}
    for document in documents:
        mine = [(ids, outcome) for ids, outcome in parts if document.id in ids]
        joined = sorted({i for ids, _ in mine for i in ids} - {document.id})
        text = " + ".join(outcome for _, outcome in mine)
        if len(mine) > 1:
            text += f" (split into {len(mine)})"
        if joined:
            text += f" (joined with {', '.join(joined)})"
        right = len(mine) == 1 and not joined and mine[0][1] == expected_slot(document, options)
        cells[document.id] = f"{text} {'✓' if right else '✗'}"
    return cells, seconds


# ---------------------------------------------------------------------------
# 2. Every document on its own: how each checker did
# ---------------------------------------------------------------------------


def check_documents(verifier, documents: list[PhotoDocument]) -> tuple[dict[str, str], list[float]]:
    """The single-upload check on each document, for the years its slot accepts."""
    cells, seconds = {}, []
    for document in documents:
        result = verify_document(verifier, document.files, set(document.item.accepted_years))
        issues = [str(issue) for issue in applicant_issues(result)]
        right = (not issues) == should_pass(document.item)
        cells[document.id] = f"{', '.join(issues) or 'no warning'} {'✓' if right else '✗'}"
        seconds.append((result.latency_ms or 0) / 1000)
    return cells, seconds


def summary(cells: dict[str, str], documents: list[PhotoDocument]) -> str:
    """'wrongly warned 7 of 11 NOAs; let 0 of 5 wrong documents through'."""
    good = [d for d in documents if should_pass(d.item)]
    bad = [d for d in documents if not should_pass(d.item)]
    warned = sum(not cells[d.id].startswith("no warning") for d in good)
    through = sum(cells[d.id].startswith("no warning") for d in bad)
    return (
        f"wrongly warned {warned} of {len(good)} NOAs; "
        f"let {through} of {len(bad)} wrong documents through"
    )


# ---------------------------------------------------------------------------
# The pack
# ---------------------------------------------------------------------------


def build(
    print_dir: Path,
    out_dir: Path,
    application_date: date,
    batch_ids: list[str],
    model: str | None,
    duplicate_of: tuple[str, int] = DUPLICATE_OF,
) -> list[str]:
    """Write the pack and its README; returns the README lines."""
    options = slot_options(application_date)
    documents = load_documents(print_dir, out_dir)
    documents.append(mistaken_document(out_dir, options[0].years))
    if duplicate := duplicate_document(documents, out_dir, duplicate_of):
        documents.append(duplicate)
    documents.append(proof_of_income_document(out_dir, options[1].years[0]))
    known = {document.id for document in documents}
    if unknown := sorted(set(batch_ids) - known):
        raise ValueError(f"Not in the print pack: {', '.join(unknown)}")
    batch = [document for document in documents if document.id in batch_ids]
    # Section 2: the NOA slots' check, so neither the copy nor G02 (slot P isn't checked).
    singles = [d for d in documents if not d.repeats and not d.slot]
    max_files = Settings().max_files_per_batch
    if sum(len(document.files) for document in batch) > max_files:
        raise ValueError(f"A batch can hold at most {max_files} files.")

    (out_dir / "batch").mkdir(exist_ok=True)
    for old in [*(out_dir / "batch").glob("*.jpg"), *(out_dir / "batch").glob("*.pdf")]:
        old.unlink()
    for document in batch:
        for path in document.files:
            (out_dir / "batch" / path.name).write_bytes(path.read_bytes())

    # Sorting: the rules, the model alone, and both merged (what the app uses, decision 76).
    sorters = {"Rules": "rules"}
    checkers = {"Rules": "rules"}
    if model:
        sorters[f"Model ({model})"] = f"vlm:{model}"
        sorters[f"Rules + model ({model})"] = f"rules+vlm:{model}"
        checkers[f"Model ({model})"] = f"vlm:{model}"

    sorted_by, sort_seconds, checked_by, check_seconds = {}, {}, {}, {}
    for label, name in sorters.items():
        sorted_by[label], sort_seconds[label] = sort_batch(
            make_page_classifier(name), batch, options
        )
    for label, name in checkers.items():
        checked_by[label], check_seconds[label] = check_documents(make_verifier(name), singles)

    labels, check_labels = list(sorters), list(checkers)
    slot_text = ", ".join(f"{o.slot} ({o.years[0]})" for o in options if o.years)
    lines = [
        "# Photo demo pack (synthetic, SPECIMEN-stamped, photographed)",
        "",
        f"Made for an application dated {application_date.isoformat()} with one adult; the "
        f"slots ask for {slot_text}, plus the optional P (Proof of Income Statement) and I (ID "
        "or status document). The photos are Tabeen's iPhone photos of the printed print "
        "pack (data/print), copied as an upload stores them (no metadata). G01 is a generated "
        "invoice (PDF), the document chosen by mistake: the batch should flag it and leave it "
        f"out. {DUPLICATE_ID} is a photo chosen twice: it should be flagged as a duplicate and "
        f"left out. {PROOF_ID} is a generated Proof of Income Statement (PDF): it should go to "
        "slot P. True answers come from the generator.",
        "",
        "## 1. Upload everything at once (the live demo)",
        "",
        "Choose every file in `batch/` together. Where each document should go, and where each "
        "page classifier put it (the files in name order, as a file picker lists them):",
        "",
        "| Document | What it is | Photos | Should go to | " + " | ".join(labels) + " |",
        "| --- | --- | --- | --- | " + " | ".join("---" for _ in labels) + " |",
    ]
    for document in batch:
        names = ", ".join(path.name for path in document.files)
        lines.append(
            f"| {document.id} | {document.what} | {names} | {expected_slot(document, options)} | "
            + " | ".join(sorted_by[label][document.id] for label in labels)
            + " |"
        )
    lines += [
        "",
        *(
            f"- {label}: sorted {sum(len(d.files) for d in batch)} files in "
            f"{sort_seconds[label]:.1f} s."
            for label in labels
        ),
        *(
            [
                "",
                "Times: Ollama keeps the pages it has just seen, so the second run with the model "
                "(Rules + model) reuses the first's work and looks faster than it is on its own.",
            ]
            if model
            else []
        ),
        "",
        "## 2. Every document, uploaded on its own",
        "",
        "Each document checked for the years its slot accepts, as a single upload would be. "
        "✓ means the applicant would see the right thing: no warning for a good NOA, a warning "
        "for anything else.",
        "",
        "| Document | What it is | Should get | " + " | ".join(check_labels) + " |",
        "| --- | --- | --- | " + " | ".join("---" for _ in check_labels) + " |",
    ]
    for document in singles:
        should = "no warning" if should_pass(document.item) else "a warning"
        lines.append(
            f"| {document.id} | {document.what} | {should} | "
            + " | ".join(checked_by[label][document.id] for label in check_labels)
            + " |"
        )
    lines += [
        "",
        *(
            f"- {label}: {summary(checked_by[label], singles)}; median "
            f"{statistics.median(check_seconds[label]):.1f} s per document."
            for label in check_labels
        ),
        "",
        f"{len(singles)} documents are far too few for a rate: they show a direction. The "
        "print pack's first batch is in the training split (dataset v2 spec), so a fine-tuned "
        "model shown on it is being shown pages it learned from.",
        "",
    ]
    (out_dir / "README.md").write_text("\n".join(lines))
    return lines


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m lintel.generator.photo_demo")
    parser.add_argument("--print-pack", type=Path, default=Path("data/print"))
    parser.add_argument("--out", type=Path, default=Path("data/demo-photos"))
    parser.add_argument(
        "--application-date",
        type=date.fromisoformat,
        default=None,
        help="YYYY-MM-DD; default today in Pacific time, like a new application",
    )
    parser.add_argument(
        "--batch",
        default=",".join(DEFAULT_BATCH),
        help=f"print-pack documents in the live batch (default {','.join(DEFAULT_BATCH)})",
    )
    parser.add_argument("--model", help="an Ollama model to compare with the rules")
    args = parser.parse_args(argv)

    lines = build(
        args.print_pack,
        args.out,
        args.application_date or application_date_now(),
        [doc_id.strip() for doc_id in args.batch.split(",") if doc_id.strip()],
        args.model,
    )
    print("\n".join(lines))


if __name__ == "__main__":
    main()
