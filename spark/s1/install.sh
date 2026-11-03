#!/bin/bash
# Spark session 1, step 3 (RUNBOOK.md), INSIDE the container: Unsloth and what it needs, keeping
# the container's own PyTorch (NVIDIA's CUDA build for this GPU). Takes a few minutes.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p results

# Never let pip swap the container's torch for another build: pin what's installed.
pip list --format=freeze | grep -iE '^(torch|torchvision|triton)==' > /tmp/keep.txt || true
echo "Keeping:"; cat /tmp/keep.txt

pip install -q --no-deps "unsloth==2026.10.11" "unsloth_zoo==2026.10.11"
pip install -q -c /tmp/keep.txt \
  "transformers==5.17.0" "trl>=0.18.2,<=1.15.0,!=0.19.0" "peft>=0.18.0" \
  "datasets>=3.4.1,<5.0.0,!=4.0.*,!=4.1.0,!=4.4.*,!=4.5.0" "accelerate>=0.34.1" \
  "bitsandbytes>=0.45.5,!=0.46.0,!=0.48.0" torchao cut_cross_entropy einops sentencepiece \
  protobuf msgspec tyro hf_transfer "huggingface_hub>=0.34.0" diffusers typer rich pydantic \
  pyyaml "json5>=0.9.25" nest-asyncio "structlog>=24.1.0" "certifi>=2026.10.19"

python - <<'PY'
import torch
print("torch", torch.__version__, "| CUDA available:", torch.cuda.is_available())
print("GPU:", torch.cuda.get_device_name(0))
import unsloth  # noqa: F401  (before transformers)
import peft, transformers, trl
print("unsloth", unsloth.__version__, "| transformers", transformers.__version__,
      "| trl", trl.__version__, "| peft", peft.__version__)
PY
pip freeze > results/pip-freeze.txt
echo "Installed. Versions saved to results/pip-freeze.txt"
