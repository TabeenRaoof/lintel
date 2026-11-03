"""
Builds the folder for Spark session 2 (decision 70):

  - check/: page 1 of every document in the synthetic test set and the printed-photo set, exactly
    as the app sends it to a model, for ask.py and load.py (part A of the runbook);
  - app/ and demo/: the app's code, its built web pages, its pinned Python packages and the two
    demo packs, to run the app on the Spark (part B, only with the organizer's OK).

    (cd frontend && npm run build)              # the web pages, if the front end changed
    uv run python spark/s2/make_kit.py          # -> data/spark-s2/lintel-s2/

Only synthetic documents stamped SPECIMEN (guardrails 3 and 4): data/test (seed 7331, the set
every model so far was scored on) and Tabeen's photos of the printed print pack. Each page is
encoded again from its pixels, so no photo metadata (location, camera) goes with it. data/ is
gitignored, so the kit is never committed. The app's code holds no secrets (guardrail 7).
"""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from lintel.evaluation.manifest import Dataset, load_manifest, resolve_files
from lintel.verification.vlm import CHAT_SETTINGS, IMAGE_MAX_SIDE, PROMPT, first_page_as_jpeg

HERE = Path(__file__).parent
SCRIPTS = ["RUNBOOK.md", "common.py", "ask.py", "load.py", "setup_app.sh", "run_app.sh", "paths.sh"]
REPO = HERE.parents[1]
DEMOS = {"pack": Path("data/demo"), "photos": Path("data/demo-photos")}
SETS = {"test": Path("data/test/manifest.jsonl"), "print": Path("data/print/manifest.jsonl")}


def build(sets: dict[str, Path], out: Path) -> int:
    if out.exists():
        shutil.rmtree(out)
    check = out / "check"
    (check / "images").mkdir(parents=True)
    rows = []
    for name, manifest in sets.items():
        for item in load_manifest(manifest):
            if item.dataset == Dataset.REAL:
                raise ValueError("Real documents never go to the Spark (guardrail 3).")
            jpeg = first_page_as_jpeg(resolve_files(item, manifest), IMAGE_MAX_SIDE)
            image = f"images/{item.id}.jpg"
            (check / image).write_bytes(jpeg)
            rows.append(
                {
                    "id": item.id,
                    "set": name,
                    "image": image,
                    "sha256": hashlib.sha256(jpeg).hexdigest(),
                    "true_class": item.true_class.value,
                    "true_year": item.true_year,
                    "true_readable": item.true_readable,
                }
            )
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Two documents share an id.")
    (check / "requests.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    (check / "request.json").write_text(json.dumps({"prompt": PROMPT, **CHAT_SETTINGS}, indent=2))
    for name in SCRIPTS:
        shutil.copy2(HERE / name, out / name)
    (out / "results").mkdir()
    add_app(out)
    return len(rows)


def add_app(out: Path) -> None:
    """The app as it runs on the Mac: code, built web pages, exact package versions, demo packs."""
    dist = REPO / "frontend" / "dist"
    if not (dist / "index.html").exists():
        raise FileNotFoundError("No built front end: run (cd frontend && npm run build) first.")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(REPO / "src" / "lintel", out / "app" / "src" / "lintel", ignore=ignore)
    shutil.copytree(dist, out / "app" / "frontend" / "dist")
    requirements = subprocess.run(
        ["uv", "export", "--no-dev", "--no-hashes", "--no-emit-project", "--frozen"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    (out / "app" / "requirements.txt").write_text(requirements)
    for name, folder in DEMOS.items():
        if folder.exists():
            shutil.copytree(folder, out / "demo" / name)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="spark/s2/make_kit.py")
    parser.add_argument("--out", type=Path, default=Path("data/spark-s2/lintel-s2"))
    args = parser.parse_args(argv)
    count = build(SETS, args.out)
    size = sum(path.stat().st_size for path in args.out.rglob("*") if path.is_file())
    print(f"{count} pages in {args.out} ({size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
