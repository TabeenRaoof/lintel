"""
The demo pack: a handful of clearly named synthetic files for the live demo, each with the
result it should get, checked before the demo rather than discovered during it.

    uv run python -m lintel.generator.demo --out data/demo
    uv run python -m lintel.generator.demo --out data/demo --application-date 2026-11-12

The tax years follow the application date (default: today in Pacific time, like the app), so the
clean NOAs always match the slots a new application asks for. Every page carries the SPECIMEN
stamp like everything else the generator makes, and data/ is gitignored (guardrail 4).

The pack is checked with the rules pipeline, the app's default fast check (decision 43), and the
expected and actual results are written to README.md in the output folder.
"""

import argparse
import random
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pymupdf

from lintel.app.messages import applicant_message
from lintel.app.services import application_date_now
from lintel.generator import negatives
from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.noa import NoaSpec, build_noa
from lintel.generator.render import make_scanned_pdf, render_pages, save_photos
from lintel.generator.stamp import save_pdf
from lintel.verification.contract import applicant_issues
from lintel.verification.decide import verify_document
from lintel.verification.pipeline import RulesVerifier
from lintel.verification.year_rule import required_slots

SEED = 12  # fixed, so the pack is the same every time for the same application date


@dataclass
class DemoFile:
    files: list[str]  # file names in the output folder (photos: one per page)
    what: str  # what it is, for the README
    slot: str  # "A" or "B": which slot to upload it to
    expected: list[str]  # applicant issue codes it should get; empty = "Looks good"


def build_demo(out_dir: Path, application_date: date, seed: int = SEED) -> list[DemoFile]:
    """Write the demo files into `out_dir` and return what each one is and should get."""
    rng, fake = random.Random(seed), make_faker(seed)
    slots = {slot.slot: slot for slot in required_slots(application_date)}
    year_a, year_b = slots["A"].preferred_year, slots["B"].preferred_year
    applicant = make_person(fake, rng)
    out_dir.mkdir(parents=True, exist_ok=True)
    pack: list[DemoFile] = []

    with tempfile.TemporaryDirectory() as scratch_name:
        scratch = Path(scratch_name)

        def text_pdf(document: pymupdf.Document, name: str) -> Path:
            path = out_dir / name
            save_pdf(document, path)  # refuses an unstamped page
            return path

        def drawn(document: pymupdf.Document, stem: str) -> list:
            """The document as page images, for scans and photos."""
            path = scratch / f"{stem}.pdf"
            save_pdf(document, path)
            return render_pages(path)

        def noa(year: int, **spec) -> pymupdf.Document:
            return build_noa(NoaSpec(tax_year=year, person=applicant, **spec), rng)

        # 1. The everyday case: downloaded from the online tax account, so it has a text layer.
        name = f"01-noa-{year_a}-downloaded.pdf"
        text_pdf(noa(year_a, page_count=3), name)
        pack.append(DemoFile([name], f"{year_a} NOA, downloaded PDF, 3 pages", "A", []))

        # 2. Phone photos, one page per photo, the second one taken sideways.
        stem = f"02-noa-{year_b}-photos"
        names, _ = save_photos(
            drawn(noa(year_b, page_count=2), stem),
            out_dir,
            stem,
            rng,
            turns=["upright", "rotated_90"],
        )
        pack.append(DemoFile(names, f"{year_b} NOA, two phone photos, page 2 sideways", "B", []))

        # 3. Last year's notice uploaded again.
        wrong_year = year_a - 3
        name = f"03-noa-{wrong_year}-wrong-year.pdf"
        text_pdf(noa(wrong_year, page_count=2), name)
        pack.append(DemoFile([name], f"{wrong_year} NOA (wrong year)", "A", ["wrong_year"]))

        # 4. The most common wrong document.
        name = "04-t4-slip.pdf"
        text_pdf(negatives.build_t4(rng, applicant, year_a, fake), name)
        pack.append(DemoFile([name], f"T4 slip for {year_a}", "A", ["not_noa"]))

        # 5. Only the first page, just to get past the step.
        name = f"05-noa-{year_a}-page-1-only.pdf"
        text_pdf(noa(year_a, page_count=3, drop_pages=[2, 3]), name)
        pack.append(DemoFile([name], f"{year_a} NOA, page 1 of 3 only", "A", ["missing_pages"]))

        # 6. A photo nobody could read.
        stem = f"06-noa-{year_b}-blurry-photo"
        names, tags = save_photos(
            drawn(noa(year_b, page_count=2), stem)[:1],
            out_dir,
            stem,
            rng,
            unreadable=True,
            turns=["upright"],
        )
        how = "too dark" if "degraded:dark" in tags else "blurred"
        pack.append(DemoFile(names, f"Photo of page 1, {how}", "B", ["unreadable"]))

        # 7. The hard negative that fooled the 7B vision model (results.md).
        name = "07-housing-office-letter.pdf"
        letter = negatives.build_agency_letter(rng, applicant, application_date.year, fake)
        text_pdf(letter, name)
        pack.append(DemoFile([name], "Housing-office letter asking for the NOA", "A", ["not_noa"]))

        # 8. A reassessment counts as an NOA; this one was scanned on a printer.
        name = f"08-reassessment-{year_a}-scanned.pdf"
        make_scanned_pdf(
            drawn(noa(year_a, page_count=3, reassessment=True), "reassessment"),
            out_dir / name,
            rng,
        )
        pack.append(DemoFile([name], f"{year_a} Notice of Reassessment, scanned", "A", []))

    return pack


def check_pack(out_dir: Path, pack: list[DemoFile], application_date: date) -> list[str]:
    """
    Run each file through the rules pipeline, as the app would, and return README lines with
    the applicant's message next to what was expected.
    """
    slots = {slot.slot: slot for slot in required_slots(application_date)}
    verifier = RulesVerifier()
    lines = [
        "| File | What it is | Slot | Expected | Got | Applicant sees |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in pack:
        slot = slots[item.slot]
        years = [slot.preferred_year, *sorted(slot.accepted_years - {slot.preferred_year})]
        result = verify_document(verifier, [out_dir / f for f in item.files], slot.accepted_years)
        got = [str(issue) for issue in applicant_issues(result)]
        messages = [
            applicant_message(issue, years, result.tax_year, result.looks_like)
            for issue in applicant_issues(result)
        ]
        seen = " ".join(messages) or f"Looks good, tax year {result.tax_year} found"
        mark = "✓" if got == item.expected else "✗ DIFFERENT"
        lines.append(
            f"| {', '.join(item.files)} | {item.what} | {item.slot} ({slot.preferred_year}) "
            f"| {', '.join(item.expected) or 'ok'} | {', '.join(got) or 'ok'} {mark} | {seen} |"
        )
    return lines


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m lintel.generator.demo")
    parser.add_argument("--out", type=Path, default=Path("data/demo"))
    parser.add_argument(
        "--application-date",
        type=date.fromisoformat,
        default=None,
        help="YYYY-MM-DD; default today in Pacific time, like a new application",
    )
    args = parser.parse_args(argv)
    application_date = args.application_date or application_date_now()

    pack = build_demo(args.out, application_date)
    table = check_pack(args.out, pack, application_date)
    readme = [
        "# Demo pack (synthetic, SPECIMEN-stamped)",
        "",
        f"Made for an application dated {application_date.isoformat()}. Upload each file to the "
        "slot shown; the first adult's slots ask for the years in brackets. Checked with the "
        "rules pipeline (the app's default fast check).",
        "",
        *table,
        "",
    ]
    (args.out / "README.md").write_text("\n".join(readme))
    print("\n".join(table))
    different = sum("DIFFERENT" in line for line in table)
    print(f"\n{len(pack)} demo files in {args.out}; {different} gave a different result.")


if __name__ == "__main__":
    main()
