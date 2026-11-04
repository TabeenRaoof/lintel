"""
Spark session 2, optional, at most an hour (decision 71): does qwen3:32b, reading page 1's text,
catch the look-alikes gemma3:4b called a notice, without doubting the real notices?

A doubt would only ever add a caseworker flag, never a warning for the applicant (warn, don't
block; decide.add_second_opinion). If it doubts a real notice, a person looks, and the applicant
isn't harmed. The real scoring, with that rule applied, is score.py --second on the Mac.

    python3 second.py                     # after ask.py has finished
    python3 second.py --score-only        # the score again, without asking anything

qwen3:32b can't see images, so it gets page 1's text, as the app's rules read it on the Mac: the
PDF's own text where there is one, else Tesseract (version in check/second.json), with the word
"specimen" taken out, since only synthetic pages carry it (make_kit.py). It's asked only
about the pages gemma3:4b called a notice in results/answers-gemma3_4b.jsonl, since those are the
only ones a second opinion could stop.

The look-alikes go first, then the real notices in random order: the look-alikes are few and are
what the hour is for. No new page starts after --minutes (default 50), so if time runs out, the
real notices asked are a random sample; the score says how many were asked.

Each request sets its own 4,096-token context, like the app's. Thinking is off (`think: false`,
and Qwen3's own /no_think switch at the end of the message);
each answer records whether the model reasoned anyway. Writes results/second-<model>.jsonl as it
goes (run it again to carry on where it stopped) and results/second-<model>.meta.json.
"""

import argparse
import json
import platform
import random
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from common import (
    NOTICES,
    SPARK_URL,
    get_key,
    load_set,
    percentile,
    safe_name,
    send_chat,
    server_details,
)

HERE = Path(__file__).parent


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def said(content: str | None) -> str | None:
    """The document_class in an answer, or None if there's no usable answer."""
    try:
        return json.loads(content).get("document_class")
    except (TypeError, ValueError, AttributeError):
        return None


def to_ask(pages: list[dict], first_answers: list[dict], seed: int) -> list[dict]:
    """The pages the first model called a notice: look-alikes first, then the real notices."""
    called_notice = {row["id"] for row in first_answers if said(row.get("content")) in NOTICES}
    chosen = [page for page in pages if page["id"] in called_notice]
    lookalikes = [page for page in chosen if page["true_class"] not in NOTICES]
    notices = [page for page in chosen if page["true_class"] in NOTICES]
    random.Random(seed).shuffle(notices)
    return lookalikes + notices


def score(pages: list[dict], first_answers: list[dict], rows: list[dict]) -> list[str]:
    """What the second model said, for the look-alikes and for the real notices."""
    called = to_ask(pages, first_answers, seed=0)
    lines = []
    for label, is_notice in (("look-alikes", False), ("real notices", True)):
        group = {page["id"] for page in called if (page["true_class"] in NOTICES) == is_notice}
        answered = [row for row in rows if row["id"] in group and not row["error"]]
        answers = Counter(said(row["content"]) for row in answered)
        not_notice = sum(count for name, count in answers.items() if name not in NOTICES)
        lines.append(
            f"{label} the first model called a notice: {len(group)}, asked {len(answered)}, "
            f"would flag {not_notice} for a caseworker (said "
            f"{dict(sorted(answers.items(), key=str))})"
        )
    errors = sum(bool(row["error"]) for row in rows)
    thought = sum(bool(row.get("thought")) for row in rows)
    lines.append(f"errors {errors}, answers that reasoned first {thought}")
    return lines


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="second.py")
    parser.add_argument("--model", default="qwen3:32b")
    parser.add_argument("--first", default="gemma3:4b", help="whose answers pick the pages")
    parser.add_argument("--url", default=SPARK_URL)
    parser.add_argument("--no-key", action="store_true", help="for a local Ollama (the Mac)")
    parser.add_argument("--workers", type=int, default=2, help="requests at the same time")
    parser.add_argument("--minutes", type=float, default=50, help="no new page after this")
    parser.add_argument("--seed", type=int, default=7, help="the order of the real notices")
    parser.add_argument("--score-only", action="store_true")
    parser.add_argument("--set", default=str(HERE / "check"))
    parser.add_argument("--out-dir", default=str(HERE / "results"))
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)  # progress shows in a log file as it happens

    folder, out_dir = Path(args.set), Path(args.out_dir)
    _, pages = load_set(folder)
    settings = json.loads((folder / "second.json").read_text())
    texts = {row["id"]: row["text"] for row in read_jsonl(folder / "texts.jsonl")}
    first_answers = read_jsonl(out_dir / f"answers-{safe_name(args.first)}.jsonl")
    if not first_answers:
        raise SystemExit(f"No answers from {args.first} yet: run ask.py first.")
    out_path = out_dir / f"second-{safe_name(args.model)}.jsonl"

    if not args.score_only:
        key = get_key(args.no_key)
        meta = server_details(args.url, key, args.model)
        meta.update(
            machine=platform.node(),
            first=args.first,
            workers=args.workers,
            minutes=args.minutes,
            seed=args.seed,
            started=time.strftime("%F %T"),
            text_source=settings["text_source"],
        )
        if "details" not in meta:
            print(f"Warning: {args.model} isn't in the server's model list ({meta}).")
        out_path.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2))

        done = {row["id"] for row in read_jsonl(out_path)}
        todo = [page for page in to_ask(pages, first_answers, args.seed) if page["id"] not in done]
        print(f"{len(done)} already answered, {len(todo)} to ask, for at most {args.minutes} min")
        stop_at = time.monotonic() + args.minutes * 60

        def ask(page: dict) -> dict | None:
            if time.monotonic() > stop_at:
                return None  # out of time: not started
            message = settings["prompt"].replace("{text}", texts[page["id"]])
            body = {"model": args.model, "messages": [{"role": "user", "content": message}]}
            record = send_chat(args.url, key, body | settings["request"])
            return {"id": page["id"], "set": page["set"], **record}

        with open(out_path, "a") as out, ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(ask, page) for page in todo]
            for count, future in enumerate(as_completed(futures), start=1):
                row = future.result()
                if row is None:
                    continue
                out.write(json.dumps({**row, "model": args.model}) + "\n")
                out.flush()
                status = "ok" if row["error"] is None else row["error"][:80]
                print(f"[{count}/{len(todo)}] {row['id']}: {status} ({row['seconds']:.1f} s)")

    rows = read_jsonl(out_path)
    seconds = [row["seconds"] for row in rows if row["error"] is None]
    if seconds:
        print(
            f"\nseconds per page: median {statistics.median(seconds):.1f}, "
            f"95th percentile {percentile(seconds, 0.95):.1f}"
        )
    for line in score(pages, first_answers, rows):
        print(line)
    print(f"answers in {out_path}")


if __name__ == "__main__":
    main()
