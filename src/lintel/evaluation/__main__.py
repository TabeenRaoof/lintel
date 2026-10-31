"""
Command line for the evaluation.

    # run a backend over a manifest (resumes if the output file already has rows)
    uv run python -m lintel.evaluation run --manifest data/synthetic/manifest.jsonl \
        --backend text_layer --out eval_results/text_layer.jsonl

    # the 20-item benchmark, 4 requests at a time
    uv run python -m lintel.evaluation run ... --limit 20 --workers 4

    # report on a finished results file
    uv run python -m lintel.evaluation report eval_results/text_layer.jsonl

    # do two checkers agree, and is agreement a sign of being right?
    uv run python -m lintel.evaluation compare eval_results/a.jsonl eval_results/b.jsonl

    # the real held-out set: counts only, nothing per item is written
    uv run python -m lintel.evaluation run --manifest ~/private/real/manifest.jsonl \
        --backend rules --aggregate-only --report-out ~/private/real/rules-counts.md
"""

import argparse
import json
import sys
from pathlib import Path

from lintel.evaluation.backends import BACKEND_HELP, make_verifier
from lintel.evaluation.manifest import photo_manifest
from lintel.evaluation.metrics import build_report, compare_runs
from lintel.evaluation.runner import load_rows, run_evaluation, stderr_log


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m lintel.evaluation")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run a backend over a manifest")
    run.add_argument("--manifest", type=Path, required=True)
    run.add_argument("--backend", required=True, help=BACKEND_HELP)
    run.add_argument(
        "--out", type=Path, help="results file (JSONL); required unless aggregate-only"
    )
    run.add_argument("--limit", type=int, help="only the first N items (after filters)")
    run.add_argument("--workers", type=int, default=1, help="checks running at the same time")
    run.add_argument("--input-types", nargs="*", help="e.g. text_pdf photo")
    run.add_argument("--datasets", nargs="*", help="e.g. synthetic_positive hard_negative")
    run.add_argument("--aggregate-only", action="store_true", help="real set: counts only")
    run.add_argument("--report-out", type=Path, help="also write the Markdown report here")

    report = commands.add_parser("report", help="report on a results file")
    report.add_argument("results", type=Path)
    report.add_argument("--out", type=Path, help="write the Markdown report here")
    report.add_argument("--title", help="report title (default: the file name)")

    compare = commands.add_parser("compare", help="agreement between two results files")
    compare.add_argument("results_a", type=Path)
    compare.add_argument("results_b", type=Path)

    photos = commands.add_parser(
        "photos-manifest", help="write a manifest for a folder of everyday photos (not NOAs)"
    )
    photos.add_argument("folder", type=Path)

    args = parser.parse_args(argv)

    if args.command == "photos-manifest":
        lines = photo_manifest(args.folder)
        manifest_path = args.folder / "manifest.jsonl"
        manifest_path.write_text("".join(json.dumps(line) + "\n" for line in lines))
        print(f"{len(lines)} photos -> {manifest_path}", file=sys.stderr)
        return 0

    if args.command == "compare":
        print(
            compare_runs(
                load_rows(args.results_a),
                load_rows(args.results_b),
                args.results_a.stem,
                args.results_b.stem,
            )
        )
        return 0

    if args.command == "run":
        verifier = make_verifier(args.backend)
        rows = run_evaluation(
            verifier=verifier,
            manifest_path=args.manifest,
            rows_path=args.out,
            limit=args.limit,
            workers=args.workers,
            input_types=args.input_types,
            datasets=args.datasets,
            aggregate_only=args.aggregate_only,
            log=stderr_log,
        )
        title = f"Evaluation: {args.backend}"
        text = build_report(rows, title, verifier.describe())

    else:
        rows = load_rows(args.results)
        if not rows:
            print(f"No rows in {args.results}", file=sys.stderr)
            return 1
        title = args.title or f"Evaluation: {args.results.stem}"
        text = build_report(rows, title, rows[0].get("backend_info"))

    out_path = args.report_out if args.command == "run" else args.out
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"Report written to {out_path}", file=sys.stderr)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
