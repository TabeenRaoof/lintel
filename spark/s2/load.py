"""
Spark session 2: how many pages a minute the machine answers when several people use it at once
(the "one machine for the office" claim, decision 70).

    python3 load.py --model gemma3:4b                                        # on the Spark
    python3 load.py --model gemma3:4b --url http://localhost:11434 --no-key  # the same on the Mac

One warm-up request first (it loads the model), then each level sends the app's own request for
max(12, 3 x level) pages, that many at a time. Every request uses a different page from check/,
picked at random for each run: Ollama keeps the work for pages it saw recently, and a page it has
just answered comes back several times faster (seen on the Mac: 0.5 s against 2.5 s), which would
flatter the numbers. So run this before ask.py, which sends every page. Writes
results/load-<model>.json and prints pages per minute and seconds per page (median, 95th
percentile) for each level.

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

from common import SPARK_URL, ask_once, get_key, load_set, percentile, safe_name, server_details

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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="load.py")
    parser.add_argument("--model", required=True)
    parser.add_argument("--url", default=SPARK_URL)
    parser.add_argument("--no-key", action="store_true", help="for a local Ollama (the Mac)")
    parser.add_argument("--levels", type=int, nargs="+", default=[1, 4, 8, 16])
    parser.add_argument("--set", default=str(HERE / "check"))
    parser.add_argument("--out-dir", default=str(HERE / "results"))
    parser.add_argument("--seed", type=int, help="which pages (default: different every run)")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)  # progress shows in a log file as it happens

    settings, rows = load_set(Path(args.set))
    seed = args.seed if args.seed is not None else int(time.time())
    key = get_key(args.no_key)
    sizes = [max(12, 3 * level) for level in args.levels]
    if 1 + sum(sizes) > len(rows):
        raise SystemExit(f"Not enough pages for these levels ({len(rows)} in the kit).")
    order = list(rows)
    random.Random(seed).shuffle(order)  # a mix of document kinds, and other pages each run
    jpegs = [(Path(args.set) / row["image"]).read_bytes() for row in order[: 1 + sum(sizes)]]

    def ask(jpeg: bytes) -> dict:
        return ask_once(args.url, key, args.model, settings, jpeg)

    result = server_details(args.url, key, args.model)
    result.update(machine=platform.node(), started=time.strftime("%F %T"), page_seed=seed)
    result["levels"] = []
    warm = ask(jpegs[0])
    result["warm_up_seconds"] = warm["seconds"]
    if warm["error"]:
        raise SystemExit(f"The warm-up request failed: {warm['error']}")
    print(f"warm-up {warm['seconds']:.1f} s (includes loading the model if it wasn't loaded)")

    out_path = Path(args.out_dir) / f"load-{safe_name(args.model)}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    header = ("at once", "pages", "errors", "pages/min", "median s", "p95 s")
    print("{:>8} {:>6} {:>6} {:>10} {:>9} {:>7}".format(*header))
    start = 1
    for level, size in zip(args.levels, sizes, strict=True):
        line = run_level(level, jpegs[start : start + size], ask)
        start += size
        result["levels"].append(line)
        result["finished"] = time.strftime("%F %T")
        out_path.write_text(json.dumps(result, indent=2))  # saved after every level
        print(
            f"{level:>8} {line['requests']:>6} {line['errors']:>6} {line['pages_per_minute']:>10}"
            f" {line['median_seconds']!s:>9} {line['p95_seconds']!s:>7}"
        )
        if line["first_error"]:
            print(f"         first error: {line['first_error'][:120]}")
    print(f"saved to {out_path}")


if __name__ == "__main__":
    main()
