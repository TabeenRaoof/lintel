"""
Scores answers recorded on the Spark (ask.py) on the Mac, the same way as every other model
(decision 70): the rules part runs here, and the model's answer for each page comes from the
recording, matched by the SHA-256 of the exact JPEG that was sent.

    uv run python spark/s2/score.py <results folder>/answers-gemma3_4b.jsonl
    uv run python spark/s2/score.py <results>/answers-gemma3_4b.jsonl \
        --second <results>/second-qwen3_32b.jsonl      # with the second opinion (second.py)

Writes eval_results/spark-<model>-test.{jsonl,md} and -print.{jsonl,md} and prints the overall
lines. The reports' latency column measures only the rules part on the Mac; the model's own
seconds per page are printed separately, from the recording.

With --second, the second opinion is applied to each scored document with
decide.add_second_opinion, which can only add a caseworker flag. The applicant's warnings must
come out unchanged; the count is printed, not assumed.
"""

import argparse
import json
import statistics
import tempfile
from pathlib import Path

from lintel.evaluation.metrics import build_report
from lintel.evaluation.runner import run_evaluation
from lintel.verification.contract import CheckResult, DocumentClass, Issue, applicant_issues
from lintel.verification.decide import add_second_opinion
from lintel.verification.vlm import ReplayVisionVerifier

SETS = {"test": Path("data/test/manifest.jsonl"), "print": Path("data/print/manifest.jsonl")}


def second_answers(path: Path) -> dict[str, DocumentClass | None]:
    """Item id -> what the second model called the page (None: an error or no usable answer)."""
    answers = {}
    for line in filter(str.strip, path.read_text().splitlines()):
        row = json.loads(line)
        try:
            answers[row["id"]] = DocumentClass(json.loads(row["content"])["document_class"])
        except (TypeError, ValueError, KeyError):
            answers[row["id"]] = None
    return answers


def second_opinion_lines(rows: list[dict], second: dict, model: str) -> list[str]:
    """The second opinion applied to scored rows: caseworker flags added, warnings unchanged."""
    counts = {"miss": [0, 0, 0], "notice": [0, 0, 0]}  # documents, asked, flagged
    changed = 0
    for row in rows:
        if row["applicant_warned"]:
            group = None  # already warned: a second opinion adds nothing the applicant sees
        else:
            group = "notice" if row["should_pass"] else "miss"
        if group is None:
            continue
        counts[group][0] += 1
        if row["item_id"] not in second:
            continue
        counts[group][1] += 1
        before = CheckResult(**row["result"])
        after = add_second_opinion(before.model_copy(deep=True), second[row["item_id"]])
        changed += bool(applicant_issues(after)) != bool(applicant_issues(before))
        counts[group][2] += Issue.SECOND_OPINION_DOUBT in after.issues
    miss, notice = counts["miss"], counts["notice"]
    return [
        f"Second opinion ({model}): a caseworker flag only (decide.add_second_opinion)",
        f"- wrong documents let through: {miss[0]}, asked {miss[1]}, flagged for the caseworker "
        f"{miss[2]}",
        f"- real notices passed: {notice[0]}, asked {notice[1]}, flagged for the caseworker "
        f"{notice[2]}",
        f"- applicant warnings changed: {changed} (must be 0)",
    ]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="spark/s2/score.py")
    parser.add_argument("answers", type=Path)
    parser.add_argument("--out-dir", type=Path, default=Path("eval_results"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--second", type=Path, help="second-<model>.jsonl from second.py")
    args = parser.parse_args(argv)
    second = second_answers(args.second) if args.second else None
    second_model = args.second.stem.removeprefix("second-") if args.second else None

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
        extra = second_opinion_lines(rows, second, second_model) if second is not None else []
        rows_path.with_suffix(".md").write_text(report + "".join(f"\n{line}" for line in extra))
        lines_out = report.splitlines()
        overall = [next(line for line in lines_out if line.startswith("| Group"))]
        overall += [line for line in lines_out if line.startswith("| All")]
        print(f"\n{title}", *overall, *extra, sep="\n")
        print(f"  full report: {rows_path.with_suffix('.md')}")

    seconds = sorted(row["seconds"] for row in recorded if not row.get("error"))
    errors = sum(bool(row.get("error")) for row in recorded)
    workers = verifier.meta.get("workers")
    print(f"\nRecorded: {len(recorded)} answers, {errors} errors, {workers} at a time")
    if seconds:
        p95 = seconds[min(len(seconds) - 1, round(0.95 * len(seconds)) - 1)]
        print(f"Model seconds per page: median {statistics.median(seconds):.1f}, p95 {p95:.1f}")


if __name__ == "__main__":
    main()
