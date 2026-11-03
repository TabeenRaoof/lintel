#!/bin/bash
# Spark session 1, step 1 (RUNBOOK.md): what this machine has. Saved to results/check.txt.
set -u
cd "$(dirname "$0")"
mkdir -p results
{
  echo "== date";    date
  echo "== machine"; uname -a; head -3 /etc/os-release
  echo "== gpu";     nvidia-smi || echo "nvidia-smi FAILED"
  echo "== cuda";    nvcc --version 2>/dev/null | tail -2 || echo "nvcc not on PATH (fine if Docker works)"
  echo "== memory";  free -g
  echo "== disk";    df -h "$HOME" .
  echo "== docker";  docker --version && docker info 2>/dev/null | grep -iE "server version|runtimes"
  echo "== images";  docker images 2>&1 | head -15
  echo "== python";  python3 --version
  echo "== network: 100 MB from Hugging Face"
  curl -sL -r 0-104857599 -o /dev/null -w "HTTP %{http_code}, %{speed_download} bytes/s\n" \
    https://huggingface.co/google/gemma-4-12B-it/resolve/main/model.safetensors
} 2>&1 | tee results/check.txt
