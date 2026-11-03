#!/bin/bash
# How far each model download has got (works inside the container too).
cd "$(dirname "$0")"
python3 - <<'PY'
import json
from pathlib import Path
for folder in sorted(Path("models").glob("*/")):
    sizes = json.loads((folder / ".sizes.json").read_text())
    have = sum(min((folder / n).stat().st_size, s) for n, s in sizes.items() if (folder / n).exists())
    total = sum(sizes.values())
    done = all((folder / n).exists() and (folder / n).stat().st_size == s for n, s in sizes.items())
    print(f"{folder.name:24} {have / 1e9:6.1f} of {total / 1e9:5.1f} GB  {'COMPLETE' if done else 'downloading'}")
PY
