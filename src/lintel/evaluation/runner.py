"""
The evaluation runner: run one checker over every item in a manifest and record each result.

Built for unreliable one-hour Spark slots (Build Plan, "Requirements for the evaluation script"):
  1. Each result row is written to disk the moment it's finished, so a run killed at the end of
     a slot loses at most the items in flight.
  2. Restarting with the same output file skips every item already in it (resume).
  3. --limit runs only the first N items (the 20-item benchmark).
  4. --workers sends several items at once, to test whether parallel requests raise throughput.
  5. The checker's runtime details (model, quantization...) are recorded on every row.

Aggregate-only mode is for the real held-out set: nothing per item is written anywhere, no file
names are printed, and only the final counts are reported.
"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

from lintel.evaluation.manifest import (
    Dataset,
    ManifestItem,
    load_manifest,
    resolve_files,
    should_pass,
)
from lintel.verification.contract import Verifier, applicant_issues
from lintel.verification.decide import verify_document


def load_rows(rows_path: Path) -> list[dict]:
    """
    Read a results file written by the runner.

    If the run was killed while writing, the last line can be cut off half-way. That line is
    dropped (and removed from the file) so the item simply runs again on resume.
    """
    if not rows_path.exists():
        return []

    rows: list[dict] = []
    good_lines: list[str] = []
    had_broken_line = False

    with open(rows_path, encoding="utf-8") as rows_file:
        for line in rows_file:
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
                good_lines.append(line if line.endswith("\n") else line + "\n")
            except json.JSONDecodeError:
                had_broken_line = True  # a half-written line from an interrupted run

    if had_broken_line:
        rows_path.write_text("".join(good_lines), encoding="utf-8")

    return rows


def _write_row(rows_file, row: dict) -> None:
    """Append one row and force it onto the disk right away (flush + fsync)."""
    rows_file.write(json.dumps(row) + "\n")
    rows_file.flush()
    os.fsync(rows_file.fileno())


def _check_one(verifier: Verifier, item: ManifestItem, manifest_path: Path) -> dict:
    """Run one item through the checker and build its result row."""
    files = resolve_files(item, manifest_path)
    result = verify_document(verifier, files, set(item.accepted_years))

    return {
        # The ground truth travels with the result, so a results file can be reported on its own.
        "item_id": item.id,
        "dataset": item.dataset.value,
        "input_type": item.input_type.value,
        "true_class": item.true_class.value,
        "true_year": item.true_year,
        "should_pass": should_pass(item),
        "tags": item.tags,
        # What the checker said.
        "result": result.model_dump(mode="json"),
        "applicant_warned": len(applicant_issues(result)) > 0,
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def select_items(
    items: list[ManifestItem],
    limit: int | None = None,
    input_types: list[str] | None = None,
    datasets: list[str] | None = None,
) -> list[ManifestItem]:
    """Apply the --input-types / --datasets filters, then --limit."""
    if input_types:
        items = [item for item in items if item.input_type.value in input_types]
    if datasets:
        items = [item for item in items if item.dataset.value in datasets]
    if limit is not None:
        items = items[:limit]
    return items


def run_evaluation(
    verifier: Verifier,
    manifest_path: Path,
    rows_path: Path | None,
    limit: int | None = None,
    workers: int = 1,
    input_types: list[str] | None = None,
    datasets: list[str] | None = None,
    aggregate_only: bool = False,
    log=print,
) -> list[dict]:
    """
    Run `verifier` over the manifest. Returns every row for this output file (old and new).

    rows_path is where rows are written; it must be None in aggregate-only mode, and must be set
    otherwise.
    """
    items = select_items(load_manifest(manifest_path), limit, input_types, datasets)

    # --- Guardrails for the real held-out set ---
    has_real = any(item.dataset == Dataset.REAL for item in items)
    has_synthetic = any(item.dataset != Dataset.REAL for item in items)
    if has_real and has_synthetic:
        raise ValueError("Real and synthetic items must never be in the same run (never pooled).")
    if has_real and not aggregate_only:
        raise ValueError("The real held-out set must be run with aggregate-only mode.")
    if aggregate_only and rows_path is not None:
        raise ValueError("Aggregate-only mode writes no per-item rows; don't pass an output file.")
    if not aggregate_only and rows_path is None:
        raise ValueError("An output file is required (rows are written as they finish).")

    # Recorded on every row: which checker, which model, which settings.
    backend_info = verifier.describe()

    # --- Resume: skip what's already done ---
    existing_rows = [] if aggregate_only else load_rows(rows_path)
    done_ids = {row["item_id"] for row in existing_rows}
    todo = [item for item in items if item.id not in done_ids]

    log(f"{len(items)} items selected, {len(items) - len(todo)} already done, {len(todo)} to run")

    new_rows: list[dict] = []
    rows_file = None
    if not aggregate_only:
        rows_path.parent.mkdir(parents=True, exist_ok=True)
        rows_file = open(rows_path, "a", encoding="utf-8")

    try:
        # A thread pool runs up to `workers` checks at the same time. Threads suit this job
        # because most of the waiting is on the model server, not on our own Python code.
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = {
                pool.submit(_check_one, verifier, item, manifest_path): item for item in todo
            }

            # as_completed hands us each finished check as soon as it's done, in any order.
            # Only this loop writes to the file, so two threads never write at the same time.
            for count, future in enumerate(as_completed(futures), start=1):
                row = future.result()
                row["backend_info"] = backend_info
                new_rows.append(row)

                if aggregate_only:
                    log(f"[{count}/{len(todo)}]")  # no names, no results
                else:
                    _write_row(rows_file, row)
                    issues = ",".join(row["result"]["issues"]) or "ok"
                    log(f"[{count}/{len(todo)}] {row['item_id']}: {issues}")
    finally:
        if rows_file is not None:
            rows_file.close()

    return existing_rows + new_rows


def stderr_log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)
