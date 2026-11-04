"""
Spark session 2: how many pages a minute the machine answers when several people use it at once
(the "one machine for the office" claim, decision 70).

    python3 load.py --model gemma3:4b                                        # on the Spark
    python3 load.py --model gemma3:4b --url http://localhost:11434 --no-key  # the same on the Mac

One warm-up request first (it loads the model), then each level sends the app's own request for
max(12, 3 x level) pages, that many at a time. All the levels run once per round, and there are two
rounds (--repeats), so each level is measured at least twice and reported as a range (decision 71).
Every request uses a different page from check/, picked at random for each run: Ollama keeps the
work for pages it saw recently, and a page it has just answered comes back several times faster
(seen on the Mac: 0.5 s against 2.5 s), which would flatter the numbers. So run this before ask.py,
which sends every page.

Writes results/load-<model>-<date and time>.json (a new file each run) and prints pages per minute
and seconds per page (median, 95th percentile) for each level and round, then the ranges.

Each request sets its own 4,096-token context (the app's settings, check/request.json), so the
Spark runs the way the Mac's fair baseline did whatever its server is configured with. How many
requests the server works on at once (OLLAMA_NUM_PARALLEL) can't be set or read by a request:
ask the organizer and record it with --note.

The Spark is shared: someone else using it during the run slows it down. Start and end times
are recorded; run it again if the numbers look odd.
"""

import argparse
import json
import platform
import random
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import (
    SPARK_URL,
    ask_once,
    call,
    get_key,
    load_set,
    percentile,
    safe_name,
    server_details,
)

HERE = Path(__file__).parent


def run_level(level: int, pages: list[bytes], ask) -> dict:
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=level) as pool:
        records = list(pool.map(ask, pages))
    wall = time.perf_counter() - start
    seconds = [record["seconds"] for record in records if record["error"] is None]
    errors = [record["error"] for record in records if record["error"] is not None]
    return {
        "at_once": level,
        "requests": len(pages),
        "errors": len(errors),
        "first_error": errors[0] if errors else None,
        "wall_seconds": round(wall, 1),
        "pages_per_minute": round(len(seconds) / wall * 60, 1),
        "median_seconds": round(statistics.median(seconds), 2) if seconds else None,
        "p95_seconds": round(percentile(seconds, 0.95), 2) if seconds else None,
    }


def ranges(lines: list[dict], levels: list[int]) -> list[dict]:
    """For each level: the lowest and highest of each number over the rounds."""
    summary = []
    for level in levels:
        mine = [line for line in lines if line["at_once"] == level]

        def span(name: str, mine=mine) -> list[float] | None:
            values = [line[name] for line in mine if line[name] is not None]
            return [min(values), max(values)] if values else None

        summary.append(
            {
                "at_once": level,
                "rounds": len(mine),
                "errors": sum(line["errors"] for line in mine),
                "pages_per_minute": span("pages_per_minute"),
                "median_seconds": span("median_seconds"),
                "p95_seconds": span("p95_seconds"),
            }
        )
    return summary


def by_round(lines: list[dict]) -> list[dict]:
    """
    Pages a minute over each whole round, every level together: sustained throughput. A machine
    that heats up or gets busier answers fewer pages in round 2 (the Mac: up to a third fewer).
    """
    rounds = []
    for number in sorted({line["round"] for line in lines}):
        mine = [line for line in lines if line["round"] == number]
        pages = sum(line["requests"] - line["errors"] for line in mine)
        wall = sum(line["wall_seconds"] for line in mine)
        rounds.append(
            {
                "round": number,
                "pages": pages,
                "wall_seconds": round(wall, 1),
                "pages_per_minute": round(pages / wall * 60, 1) if wall else None,
            }
        )
    return rounds


def shown(span: list[float] | None) -> str:
    return "-" if span is None else f"{span[0]}-{span[1]}"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="load.py")
    parser.add_argument("--model", required=True)
    parser.add_argument("--url", default=SPARK_URL)
    parser.add_argument("--no-key", action="store_true", help="for a local Ollama (the Mac)")
    parser.add_argument("--levels", type=int, nargs="+", default=[1, 4, 8, 16])
    parser.add_argument("--set", default=str(HERE / "check"))
    parser.add_argument("--out-dir", default=str(HERE / "results"))
    parser.add_argument("--seed", type=int, help="which pages (default: different every run)")
    parser.add_argument("--repeats", type=int, default=2, help="rounds over every level")
    parser.add_argument("--note", help="kept with the results, e.g. OLLAMA_NUM_PARALLEL=4")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)  # progress shows in a log file as it happens

    settings, rows = load_set(Path(args.set))
    seed = args.seed if args.seed is not None else int(time.time())
    key = get_key(args.no_key)
    sizes = [max(12, 3 * level) for level in args.levels]
    needed = 1 + args.repeats * sum(sizes)  # no page is sent twice in a run
    if needed > len(rows):
        raise SystemExit(f"Not enough pages for these levels ({len(rows)} in the kit).")
    order = list(rows)
    random.Random(seed).shuffle(order)  # a mix of document kinds, and other pages each run
    jpegs = [(Path(args.set) / row["image"]).read_bytes() for row in order[:needed]]

    def ask(jpeg: bytes) -> dict:
        return ask_once(args.url, key, args.model, settings, jpeg)

    result = server_details(args.url, key, args.model)
    result.update(machine=platform.node(), started=time.strftime("%F %T"), page_seed=seed)
    result.update(note=args.note, repeats=args.repeats, levels=[])
    warm = ask(jpegs[0])
    result["warm_up_seconds"] = warm["seconds"]
    if warm["error"]:
        raise SystemExit(f"The warm-up request failed: {warm['error']}")
    print(f"warm-up {warm['seconds']:.1f} s (includes loading the model if it wasn't loaded)")
    # How the server runs the model now (memory, context). How many requests it works on at once
    # is a server setting no request can change or read: ask the organizer and use --note.
    try:
        loaded = call(args.url, key, "/api/ps").get("models", [])
        result["loaded"] = [entry for entry in loaded if entry.get("name") == args.model]
    except Exception as exc:
        result["loaded"] = f"unknown ({type(exc).__name__})"

    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_path = Path(args.out_dir) / f"load-{safe_name(args.model)}-{stamp}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    header = ("round", "at once", "pages", "errors", "pages/min", "median s", "p95 s")
    print("{:>5} {:>8} {:>6} {:>6} {:>10} {:>9} {:>7}".format(*header))
    start = 1
    for round_number in range(1, args.repeats + 1):
        for level, size in zip(args.levels, sizes, strict=True):
            line = {"round": round_number, **run_level(level, jpegs[start : start + size], ask)}
            start += size
            result["levels"].append(line)
            result["ranges"] = ranges(result["levels"], args.levels)
            result["by_round"] = by_round(result["levels"])
            result["finished"] = time.strftime("%F %T")
            out_path.write_text(json.dumps(result, indent=2))  # saved after every level
            print(
                f"{round_number:>5} {level:>8} {line['requests']:>6} {line['errors']:>6}"
                f" {line['pages_per_minute']:>10} {line['median_seconds']!s:>9}"
                f" {line['p95_seconds']!s:>7}"
            )
            if line["first_error"]:
                print(f"               first error: {line['first_error'][:120]}")

    print("\nranges over the rounds (lowest-highest):")
    header = ("at once", "rounds", "errors", "pages/min", "median s", "p95 s")
    print("{:>8} {:>6} {:>6} {:>12} {:>12} {:>12}".format(*header))
    for line in result["ranges"]:
        print(
            f"{line['at_once']:>8} {line['rounds']:>6} {line['errors']:>6}"
            f" {shown(line['pages_per_minute']):>12} {shown(line['median_seconds']):>12}"
            f" {shown(line['p95_seconds']):>12}"
        )
    if args.repeats > 1:
        print("\nround by round, every level together (sustained throughput):")
        first = result["by_round"][0]["pages_per_minute"]
        for line in result["by_round"]:
            change = ""
            if line["round"] > 1 and first and line["pages_per_minute"] is not None:
                change = f"  ({(line['pages_per_minute'] / first - 1) * 100:+.0f}% against round 1)"
            print(
                f"  round {line['round']}: {line['pages_per_minute']} pages/min "
                f"({line['pages']} pages in {line['wall_seconds']} s){change}"
            )
    print(f"saved to {out_path}")


if __name__ == "__main__":
    main()
