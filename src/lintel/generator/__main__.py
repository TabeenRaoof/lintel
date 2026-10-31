"""
Generate the synthetic test set.

    uv run python -m lintel.generator --out data/synthetic            # ~600 items
    uv run python -m lintel.generator --out data/smoke --scale 0.05    # a small one for trying
"""

import argparse
from dataclasses import fields
from pathlib import Path

from lintel.generator.build import Counts, build_dataset


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m lintel.generator")
    parser.add_argument("--out", type=Path, required=True, help="output folder (under data/)")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--scale", type=float, default=1.0, help="multiply every count")
    args = parser.parse_args(argv)

    counts = Counts()
    if args.scale != 1.0:
        for f in fields(Counts):
            value = getattr(counts, f.name)
            if isinstance(value, int):
                setattr(counts, f.name, max(1, round(value * args.scale)))

    build_dataset(args.out, seed=args.seed, counts=counts)


if __name__ == "__main__":
    main()
