"""
Scores answers recorded on the Spark (ask.py) on the Mac, the same way as every other model
(decision 70): the rules part runs here, and the model's answer for each page comes from the
recording, matched by the SHA-256 of the exact JPEG that was sent.

    uv run python spark/s2/score.py <results folder>/answers-gemma3_4b.jsonl

Writes eval_results/spark-<model>-test.{jsonl,md} and -print.{jsonl,md} and prints the overall
lines. The reports' latency column measures only the rules part on the Mac; the model's own
seconds per page are printed separately, from the recording.
"""

import argparse
import json
import statistics
import tempfile
from pathlib import Path

from lintel.evaluation.metrics import build_report
from lintel.evaluation.runner import run_evaluation
from lintel.verification.vlm import ReplayVisionVerifier

SETS = {"test": Path("data/test/manifest.jsonl"), "print": Path("data/print/manifest.jsonl")}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="spark/s2/score.py")
    parser.add_argument("answers", type=Path)
    parser.add_argument("--out-dir", type=Path, default=Path("eval_results"))
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)

    verifier = ReplayVisionVerifier(args.answers)
    recorded = list(verifier.answers.values())
    answered = {row["id"] for row in recorded}
    name = verifier.model.replace(":", "_").replace("/", "_")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    for set_name, manifest in SETS.items():
        lines = [line for line in manifest.read_text().splitlines() if line.strip()]
        chosen = [line for line in lines if json.loads(line)["id"] in answered]
        if not chosen:
            continue
        # The subset goes next to the original, because file names are relative to it.
        with tempfile.NamedTemporaryFile(
            "w", dir=manifest.parent, prefix="manifest.replay.", suffix=".jsonl", delete=False
        ) as subset:
            subset.write("\n".join(chosen) + "\n")
        rows_path = args.out_dir / f"spark-{name}-{set_name}.jsonl"
        rows_path.unlink(missing_ok=True)
        try:
            rows = run_evaluation(
                verifier, Path(subset.name), rows_path, workers=args.workers, log=lambda _: None
            )
        finally:
            Path(subset.name).unlink()
        title = f"{verifier.name} (answers recorded on {verifier.meta.get('machine', '?')}), "
        title += f"{set_name} set, {len(rows)} of {len(lines)} items"
        report = build_report(rows, title, verifier.describe())
        rows_path.with_suffix(".md").write_text(report)
        lines_out = report.splitlines()
        overall = [next(line for line in lines_out if line.startswith("| Group"))]
        overall += [line for line in lines_out if line.startswith("| All")]
        print(f"\n{title}", *overall, f"  full report: {rows_path.with_suffix('.md')}", sep="\n")

    seconds = sorted(row["seconds"] for row in recorded if not row.get("error"))
    errors = sum(bool(row.get("error")) for row in recorded)
    workers = verifier.meta.get("workers")
    print(f"\nRecorded: {len(recorded)} answers, {errors} errors, {workers} at a time")
    if seconds:
        p95 = seconds[min(len(seconds) - 1, round(0.95 * len(seconds)) - 1)]
        print(f"Model seconds per page: median {statistics.median(seconds):.1f}, p95 {p95:.1f}")


if __name__ == "__main__":
    main()
