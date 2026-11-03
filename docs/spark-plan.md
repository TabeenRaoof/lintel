# Spark plan v2

Decided by Tabeen on 2026-11-02 (decision 58). Replaces the Build Plan's use of the Spark (large-model evaluation only). The feasibility check at the bottom is Claude's, from the same day.

> **On hold (Nov 3, decision 70).** Session 1 found that students get the Spark's chat and API only: no sudo, no Docker, no new models. Fine-tuning on the Spark can't happen, so the sessions and claims 1 and 3 below don't hold as planned. What replaces them is Tabeen's call ([decisions.md](decisions.md), 70). Answers so far are under "Organizer questions". **Tabeen (Nov 3):** the API is the only way, and only on the Spark itself; the Spark comes to the presentation room on Nov 12. Session 2 (Nov 4, 2 hours) measures the API and tries the app on the Spark (decision 71, `spark/s2/`).

## Context

Hackathon judges score how much we use the DGX Spark and how we justify it: "it's faster" is not enough.

- The production app (Postgres, Alembic, CI, login, agency settings, worker) waits until after Nov 12.
- Special-needs documents are out of scope.
- Batch upload is single-adult only.
- Final presentation Nov 12.

## What the Spark has to justify

1. **Training a model a laptop can't hold:** a 16-bit LoRA of a 31B model (Gemma 4 31B, about 62 GB of weights). Spark only. Always say "16-bit LoRA of a 31B model", never "training a 31B model": 4-bit QLoRA of the 31B needs only about 22 GB (decision 60).
2. **Training where the data may live:** an agency's real documents can't go to a cloud GPU; an on-prem box can train on them. The demo uses synthetic data only.
3. **Train big, deploy small:** compare fine-tuned 12B with fine-tuned 31B and report what the large model buys, especially on real photos.
4. **Secondary:** concurrent throughput for annual-review spikes (one benchmark).

## Models

- Small: `gemma4:12b` (current best, Apache 2.0). Large: Gemma 4 31B (Apache 2.0).
- First verify LoRA fine-tuning support for both in Unsloth on the Spark. The 12B is encoder-free unified multimodal: confirm, don't assume.
- Fallback if 12B image training is unsupported: **Gemma 4 E4B** (Unsloth has vision examples for it), with a zero-shot baseline on the Mac test set first (decision 60). Qwen2.5-VL-7B (NVIDIA's own Spark fine-tuning playbook) is no longer the fallback.
- Verify the export path: trained adapter, merged model, runs on the Mac via Ollama or MLX. Tested first on the Mac with the base 12B weights standing in for merged ones: Hugging Face weights into Ollama; if that fails, a 4-bit MLX conversion with `mlx-vlm` (decision 60). **Result (decision 65):** the GGUF route works, vision and forced JSON included, so the fine-tuned model comes back as a `Q4_K_M` GGUF. See "Export test" below.

## Dataset v2 (page level)

Draft spec: [dataset-v2-spec.md](dataset-v2-spec.md). Rules from the plan:

- Labels per page: document type, page role (including "page shows line 23600"), tax year.
- Classes: NOA, reassessment, other CRA (T4, T1, benefit notices), housing-office letters, pay stubs, identity or status document (MIDV-2020 mock IDs only, CC BY-SA 2.5, check terms), other.
- Never fabricate Canadian IDs, passports, PR cards or status documents.
- Printed-and-photographed set: about 150 stamped synthetic pages, photographed by Tabeen.
- Split train, validation and test by source document: no page or photo of one document in two splits.
- Labels come from the generator only. Never use Claude or other model outputs as training labels.

## Evaluation (success bars are fixed before any training run)

- Compare base with fine-tuned, and 12B with 31B.
- Test sets: synthetic, printed photos, real NOA photos (Mac only, counts not rates).
- Metrics: page-type accuracy, page-role accuracy (income page), tax-year accuracy, NOA false rejections.
- **Fairness rule (decision 65):** every fine-tuned against base comparison runs the base model through the same export path: the same converter, runner, quantization, draft model (or none) and JSON handling. In practice the base 12B converted to GGUF exactly like the fine-tuned one, not the official Ollama tag.

## Spark sessions

- **S1:** setup, Unsloth smoke test (50 examples), export test, vLLM throughput at 1, 4, 8 and 16 concurrent requests. Model weights download on the Spark itself (decision 64). The fine-tuned model is merged and converted on the Spark with llama.cpp (build it there; same converter steps as the Mac test below) and comes back as a `Q4_K_M` GGUF (about 7.4 GB for the 12B) with its vision file (175 MB) and the LoRA adapter (decision 65). Convert the base model there too, with the same commit, for the fair comparison.
- **S1 as booked (Nov 4, 90 minutes; decision 69):** setup, downloads, the 12B smoke test and the 31B 16-bit memory and speed test only. Kit and runbook: `spark/s1/` (`uv run python spark/s1/make_kit.py`). The export test and the concurrency benchmark move to S2.
- **S2–S3:** fine-tune 12B and 31B. Planned dates: S2 Nov 6–7, S3 Nov 7–8, S4 Nov 9.
- **S4:** buffer or a second run.
- Debug the scripts on the Mac first (mlx-tune; note the API gaps).

## Demo app (minimal)

FastAPI plus SQLite: batch upload, a sorted table the applicant confirms, a simple caseworker list. **Update (decision 60):** keep the existing stack if it runs, and add no new production features before Nov 12. It runs on SQLite without Docker (checked Nov 2).

## Guardrails

Unchanged, plus: real NOAs never on the Spark, in the repo, or opened by Claude Code. Synthetic documents stamped SPECIMEN, with no government marks. No secrets in the repo.

## Feasibility check (2026-11-02)

Status: **Verified** = read in a primary source. **Unverified** = reported by a third party or inferred. **Unknown** = nothing found; S1 settles it.

| Question | Finding | Status |
| --- | --- | --- |
| Does Unsloth support Gemma 4 12B and 31B? | Unsloth's [Gemma 4 guide](https://unsloth.ai/docs/models/gemma-4/train) lists 12B, E2B, E4B, 26B-A4B and 31B, and "all vision, text, audio and RL fine-tuning". It says nothing specific about the 12B: no 12B notebook, no memory figure, no word on its missing vision encoder. The vision notebook shown is for E4B, the vision example uses 26B-A4B, and the 26B and 31B notebooks require an A100. | Listed; 12B vision **unknown** |
| Has anyone trained a vision LoRA on the 12B? | One third-party adapter ([webAI](https://huggingface.co/webAI-Official/gemma-4-12b-it-structure-lora-GGUF)): 4,836 image and text conversations, 3 epochs, trained and evaluated with vLLM; framework and hardware not named. Its notes: use 560 image tokens (1,120 garbled images in vLLM 0.28), greedy decoding, thinking off. | Unverified; shows it can be done |
| 31B memory | Unsloth: QLoRA "works with 22 GB". Weights alone are about 62 GB in BF16 and about 17–20 GB at 4-bit ([Unsloth run page](https://unsloth.ai/docs/models/gemma-4)). No figure for 16-bit LoRA training; that needs the weights plus activations, so it should fit in the Spark's 128 GB but is not measured. | QLoRA **verified**; 16-bit LoRA **unknown** |
| Does Unsloth work on the Spark? | Unsloth has a multi-arch image (`unsloth/unsloth:latest`, amd64 and arm64). The one Spark bug found, [issue 4867](https://github.com/unslothai/unsloth/issues/4867), was for GPT-OSS models, not Gemma; closed Oct 11, 2026 with a fix. A separate report (not read in full) says `uv sync` can install a CPU-only torch on aarch64, so check `torch.cuda.is_available()` first. Unsloth's Gemma 4 page has a Spark section for vLLM inference only. | Gemma training on the Spark **unknown** |
| NVIDIA's own playbook | [VLM fine-tuning](https://build.nvidia.com/spark/vlm-finetuning/overview): Qwen2.5-VL-7B with GRPO (images) and InternVL3-8B (video), a Docker image with Streamlit UIs, "2 hours for setup plus a short image training run". No export, merge or publishing steps. | Verified (fallback exists; export isn't covered) |
| Export to a GGUF | Unsloth documents `save_pretrained_gguf` (q4_k_m, q8_0, f16). The page doesn't cover merging to 16-bit or exporting the vision projector (mmproj). | **Tested Nov 2 with llama.cpp itself:** the language model and the vision file both convert. See "Export test" below |
| Loading it in Ollama | [Ollama's import docs](https://docs.ollama.com/import) cover a safetensors folder or a GGUF; they don't mention adapters, architectures or vision. One author reports that a split text plus mmproj export failed to load for a custom Gemma 4 in Ollama 0.24 and worked as one merged file. The webAI adapter's card calls its llama.cpp vision path "untested". | **Tested Nov 2:** safetensors works with images but has no forced JSON; the GGUF (split language model plus vision file) works with images and forced JSON in Ollama 0.40.13. See "Export test" below |
| mlx-tune (Mac debugging) | [Docs](https://arahim.dev/mlx-tune/vlm.html): vision LoRA with `save_pretrained_merged`; no GGUF export; batch size fixed at 1. Names Gemma 4 E2B, E4B, 26B and 31B; says nothing about the 12B. Memory figures: 32 GB+ for 7B-class models. | 12B **unknown** |
| MIDV-2020 license | The plan says CC BY-SA 2.5. The dataset's page wouldn't load (expired certificate; not bypassed) and no search result gave its terms. | **Unverified** |

What this means for the claims:

- **Claim 1 needs careful wording.** Unsloth says 31B QLoRA (4-bit) needs about 22 GB, which a 32 GB Mac could hold in principle. What a laptop can't hold is the **16-bit** 31B (about 62 GB of weights). Say "16-bit LoRA of a 31B model", not "training a 31B model" (Tabeen agreed, decision 60).
- **The export step is the critical path for the real-photo result.** The real-NOA test runs on Tabeen's Mac, so a fine-tuned model that Ollama (or MLX) can't load with vision would leave only synthetic and printed-photo results.

## Export test on the Mac (2026-11-02, decision 65)

The base `google/gemma-4-12B-it` weights (one 24 GB BF16 file, architecture `Gemma4UnifiedForConditionalGeneration`) stood in for merged fine-tuned weights. Every check used the first 20 dev items. Twenty items can't support a rate; they show whether a path works end to end and answers like the official tag.

### Round 1: safetensors into Ollama, and MLX

Page 1 only, the same prompt, and no forced JSON schema for any model, because the imported model can't force one.

| Path | What happened | Type right | Year right | Median per page |
| --- | --- | --- | --- | --- |
| Official tag `gemma4:12b-it-q4_K_M` (reference) | Ollama's llama.cpp runner | 20/20 | 14/14 | 3.1 s |
| **Ollama import:** `ollama create --quantize int4` from the Hugging Face folder | Imported in 28 s (8.1 GB). Runs on Ollama's **MLX** runner and reads images. `q4_K_M` isn't offered for this import (only int4, int8, nvfp4, mxfp4, mxfp8). **Forced JSON (`format`) is refused** ("structured output is unavailable"). Thinking is on by default, so it must be turned off, as the app already does. **Quality flag:** asked a text-only question ("Say hello in three words"), it loops ("Hello, how are? (Wait, that's not right.)…"), twice, word for word; the official tag and the GGUF import answer normally ([results.md](results.md)) | 20/20 | 14/14 | 5.9 s |
| **MLX:** `mlx_vlm.convert -q --q-bits 4` (mlx-vlm 0.7.11), run with `mlx_vlm.generate` | Converted in 12 s (6.4 GB, 4.55 bits per weight). The app can't call MLX without a server in front of it | 20/20 | 13/14 (a sideways photo with the RRSP-year trap: 2022 for 2025) | 3.0 s |

### Round 2: GGUF (Tabeen's request)

All on the Mac, with llama.cpp at commit `29c720e` (Nov 2, 2026), built with Metal:

1. `convert_hf_to_gguf.py <folder> --outtype bf16`: the language model, 23.8 GB, in 99 s. The converter's pinned `transformers` (4.57.6) can't read Gemma 4's tokenizer settings; 5.22.1 can. Pin it on the Spark too.
2. The same command with `--mmproj`: the vision file, 175 MB, in 3 s.
3. `llama-quantize … Q4_K_M`: 7.4 GB, in 80 s.
4. `ollama create` from a Modelfile copied from the official tag's (the two files, `RENDERER gemma4`, `PARSER gemma4`, its sampling settings): 10 s. Ollama reports the same architecture, quantization and vision projector (52.4 M parameters) as the official tag.

Checked through the app's own path (the vision checker, forced JSON schema, the page check), each model run alone:

| Model | Forced JSON with an image | Same answer as the official tag, item by item (type, year, issues) | Median per document | Text-only question |
| --- | --- | --- | --- | --- |
| Official tag (reference) | works | – | 4.2 s | normal |
| GGUF import | works | 20/20 (one free-text `looks_like` worded differently) | 4.6 s | normal |
| GGUF import plus the official tag's draft model | works | 20/20 (the same one) | 4.2 s | not asked |
| int4 import (round 1) | **refused** | – | – | loops |

Against the true answers, all three made no false rejections, no misses and no year errors on the 20. Round 1's no-schema check gave the same picture: 20/20 type and 14/14 year for each, at 3.5 s (official), 3.8 s (GGUF) and 3.5 s (GGUF with the draft model).

What it means:

- **The GGUF route works end to end: vision, forced JSON, the same answers.** The app runs the model unchanged: no JSON fallback (decision 65).
- **The official tag is faster because of a draft model,** a small helper (from Google's separate `gemma-4-12B-it-assistant`) that proposes tokens for the big model to accept. It changes speed, not answers. Without it the GGUF import is about 10% slower; with the official tag's draft model it matches. A fine-tuned model may accept fewer of the base draft's proposals, so it could be slower with the same draft. Under the fairness rule, base and fine-tuned use the same choice.
- **On the Spark:** llama.cpp has to be built there (CUDA, ARM). Use the same commit and the same `transformers` version, and record both with the results. The 31B's GGUF should be about 17–20 GB at 4-bit (Unsloth's figure; not measured).

## Organizer questions

Answered in session 1 (Nov 3): no sudo; Docker is installed but students can't use it; nothing is installed on request and no new models may be downloaded; the installed models run in Open WebUI (`qwen3:32b`, `qwen3:8b`, `gemma3:4b`, `nomic-embed-text:v1.5`); NVIDIA GB10, driver 580.178.04, CUDA 13.0, Ubuntu 24.04.5; 3.4 TB of free disk. Still open: laptop access to the API, API keys, the Spark during the Nov 12 presentation, and how the judges score Spark use given chat-only access.

1. Can a job keep running after a slot ends? (This decides whether 31B training can be a single run.)
2. Do files and downloaded models persist between sessions?
3. Do students get sudo? What is preinstalled (Docker, NVIDIA container toolkit, Ollama, Python)?
4. Which CUDA, driver and DGX OS versions run on the Spark?
5. Can slots be booked back to back?
6. Can a laptop reach the Spark over the network?
7. Is the Spark's disk quota enough for a 62 GB model and its checkpoints?
8. Is anyone else's job likely to share the GPU during our slot?
