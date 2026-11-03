#!/bin/bash
# Spark session 1, step 2 (RUNBOOK.md): download models into models/, every file in parallel,
# resumable (run it again to continue). Needs only curl and python3, no container.
#
#   nohup ./download.sh > results/download.log 2>&1 &     # the 12B and the 31B
#   nohup ./download.sh google/gemma-4-E4B-it > results/download-e4b.log 2>&1 &
#
# Progress: ./ready.sh   (12B: 24 GB, 31B: 63 GB, E4B: 16 GB)
set -u
cd "$(dirname "$0")"
repos=("$@")
[ ${#repos[@]} -eq 0 ] && repos=(google/gemma-4-12B-it google/gemma-4-31B-it)

for repo in "${repos[@]}"; do
  dir="models/$(basename "$repo")"
  mkdir -p "$dir"
  # The file list, and each file's size so ready.sh can tell when it's complete.
  python3 - "$repo" "$dir" <<'PY'
import json, sys, urllib.request
repo, folder = sys.argv[1], sys.argv[2]
with urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}/tree/main") as response:
    files = {item["path"]: item["size"] for item in json.load(response) if item["type"] == "file"}
open(f"{folder}/.files", "w").write("".join(name + "\n" for name in files))
open(f"{folder}/.sizes.json", "w").write(json.dumps(files))
PY
  while read -r name; do
    mkdir -p "$(dirname "$dir/$name")"
    curl -sSL -C - --retry 5 -o "$dir/$name" "https://huggingface.co/$repo/resolve/main/$name" &
  done < "$dir/.files"
done
wait
echo "finished $(date +%T)"
du -sh models/*
