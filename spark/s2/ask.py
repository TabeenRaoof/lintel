"""
Spark session 2: asks the Spark's model about every page in check/ and records the answers.

    python3 ask.py --model gemma3:4b               # all 616 pages, 4 at a time
    python3 ask.py --model gemma3:4b --limit 40    # the first 40, for a quick look

check/ holds page 1 of each document exactly as the app sends it to a model (JPEG, longest side
1280): the 600-item synthetic test set and the 16 printed-and-photographed documents. All
synthetic and stamped SPECIMEN; no real NOA (guardrail 3). The prompt and settings are the app's.

Writes results/answers-<model>.jsonl as it goes, so run it again to carry on where it stopped,
and results/answers-<model>.meta.json (what the server says about the model). Prints a rough
score at the end; the real scoring runs on the Mac (score.py), with the rules part, the same way
as every other model.
"""

import argparse
import hashlib
import json
import platform
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from common import (
    NOTICES,
    SPARK_URL,
    ask_once,
    get_key,
    load_set,
    percentile,
    safe_name,
    server_details,
)

HERE = Path(__file__).parent


def rough_score(rows: list[dict], truth: dict[str, dict]) -> str:
    """Type right on readable pages, year right on notices. A quick look, not the evaluation."""
    type_right = type_total = year_right = year_total = 0
    for row in rows:
        expected = truth[row["id"]]
        if row["error"] or not expected["true_readable"]:
            continue
        try:
            answer = json.loads(row["content"])
        except (TypeError, ValueError):
            answer = {}
        type_total += 1
        type_right += answer.get("document_class") == expected["true_class"]
        if expected["true_class"] in NOTICES:
            year_total += 1
            year_right += answer.get("tax_year") == expected["true_year"]
    return f"type right {type_right}/{type_total}, year right on notices {year_right}/{year_total}"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="ask.py")
    parser.add_argument("--model", required=True, help="e.g. gemma3:4b")
    parser.add_argument("--url", default=SPARK_URL)
    parser.add_argument("--no-key", action="store_true", help="for a local Ollama (the Mac)")
    parser.add_argument("--workers", type=int, default=4, help="requests at the same time")
    parser.add_argument("--limit", type=int, help="only the first N pages")
    parser.add_argument("--set", default=str(HERE / "check"))
    parser.add_argument("--out-dir", default=str(HERE / "results"))
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)  # progress shows in a log file as it happens

    settings, pages = load_set(Path(args.set))
    pages = pages[: args.limit] if args.limit else pages
    truth = {page["id"]: page for page in pages}
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    answers_path = out_dir / f"answers-{safe_name(args.model)}.jsonl"
    key = get_key(args.no_key)

    meta = server_details(args.url, key, args.model)
    meta.update(machine=platform.node(), workers=args.workers, started=time.strftime("%F %T"))
    if "details" not in meta:
        print(f"Warning: {args.model} isn't in the server's model list ({meta}).")
    answers_path.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2))

    done = set()
    if answers_path.exists():
        done = {json.loads(line)["id"] for line in answers_path.read_text().splitlines() if line}
    todo = [page for page in pages if page["id"] not in done]
    print(f"{len(pages)} pages, {len(done & truth.keys())} already answered, {len(todo)} to ask")

    def ask(page: dict) -> dict:
        jpeg = (Path(args.set) / page["image"]).read_bytes()
        if hashlib.sha256(jpeg).hexdigest() != page["sha256"]:
            raise SystemExit(f"{page['image']} doesn't match the kit: copy the kit again.")
        record = ask_once(args.url, key, args.model, settings, jpeg)
        return {"id": page["id"], "set": page["set"], "sha256": page["sha256"], **record}

    with open(answers_path, "a") as out, ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(ask, page) for page in todo]
        for count, future in enumerate(as_completed(futures), start=1):
            row = future.result()
            out.write(json.dumps({**row, "model": args.model}) + "\n")
            out.flush()
            status = "ok" if row["error"] is None else row["error"][:80]
            print(f"[{count}/{len(todo)}] {row['id']}: {status} ({row['seconds']:.1f} s)")

    lines = answers_path.read_text().splitlines()
    rows = [row for row in map(json.loads, lines) if row["id"] in truth]
    seconds = [row["seconds"] for row in rows if row["error"] is None]
    errors = sum(row["error"] is not None for row in rows)
    print(f"\n{len(rows)} answered, {errors} errors")
    if seconds:
        print(
            f"seconds per page with {args.workers} at a time: median "
            f"{statistics.median(seconds):.1f}, 95th percentile {percentile(seconds, 0.95):.1f}"
        )
    print(f"rough score: {rough_score(rows, truth)}")
    print(f"answers in {answers_path}")


if __name__ == "__main__":
    main()
