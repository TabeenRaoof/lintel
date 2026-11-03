"""
Builds the folder to take to Spark session 1 (decision 69): the scripts in this folder plus 50
synthetic pages for the smoke test, in one place to copy onto a USB stick.

    uv run python spark/s1/make_kit.py              # -> data/spark-s1/lintel-s1/

The pages come from the development set (data/dev: synthetic, SPECIMEN-stamped), page 1 of each
document as the app sends it to a model (JPEG, longest side 1280). Each label is the generator's
true answer from the manifest, never a model's (Spark plan v2). The smoke test only checks that
training runs and measures it, so the prompt and answer are short and simple; dataset v2 sets
the real ones.

data/ is gitignored, so the kit is never committed (guardrail 4). It holds no real documents.
"""

import argparse
import json
import random
import shutil
from pathlib import Path

from lintel.evaluation.manifest import load_manifest, resolve_files
from lintel.verification.contract import NOA_CLASSES
from lintel.verification.vlm import first_page_as_jpeg

HERE = Path(__file__).parent
SCRIPTS = ["RUNBOOK.md", "check.sh", "download.sh", "ready.sh", "install.sh", "train_smoke.py"]
SEED = 69
PER_GROUP = {"synthetic_positive": 26, "hard_negative": 12, "easy_negative": 12}  # 50 in all

PROMPT = (
    "Classify this page from a housing application. Answer in JSON with two fields: "
    '"document_class" (one of "noa", "reassessment", "other_cra", "other") and "tax_year" '
    "(the tax year it is for, or null)."
)


def answer(item) -> str:
    year = item.true_year if item.true_class in NOA_CLASSES else None
    return json.dumps({"document_class": item.true_class.value, "tax_year": year})


def build(manifest_path: Path, out: Path) -> int:
    items = [item for item in load_manifest(manifest_path) if item.true_readable]
    rng = random.Random(SEED)
    chosen = []
    for dataset, count in PER_GROUP.items():
        group = [item for item in items if item.dataset == dataset]
        chosen += rng.sample(group, count)
    rng.shuffle(chosen)

    if out.exists():
        shutil.rmtree(out)
    (out / "smoke" / "images").mkdir(parents=True)
    lines = []
    for item in chosen:
        image = f"images/{item.id}.jpg"
        (out / "smoke" / image).write_bytes(first_page_as_jpeg(resolve_files(item, manifest_path)))
        row = {"id": item.id, "image": image, "prompt": PROMPT, "answer": answer(item)}
        lines.append(json.dumps(row))
    (out / "smoke" / "train.jsonl").write_text("\n".join(lines) + "\n")
    for name in SCRIPTS:
        shutil.copy2(HERE / name, out / name)
    for name in ("check.sh", "download.sh", "ready.sh", "install.sh"):
        (out / name).chmod(0o755)
    (out / "results").mkdir()
    return len(chosen)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="spark/s1/make_kit.py")
    parser.add_argument("--manifest", type=Path, default=Path("data/dev/manifest.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("data/spark-s1/lintel-s1"))
    args = parser.parse_args(argv)
    count = build(args.manifest, args.out)
    size = sum(path.stat().st_size for path in args.out.rglob("*") if path.is_file())
    print(f"{count} pages and {len(SCRIPTS)} scripts in {args.out} ({size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
