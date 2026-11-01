# Vision-model shortlist (T9)

Researched 2026-10-31 from Ollama's library pages, the official model cards and third-party sources. **Approved by Tabeen on Oct 31** (decision 48). Every model is used as its instruction-tuned version at Q4_K_M, with thinking off (decisions 49 and 50).

## What the model has to do

Look at page 1 only and answer in compact JSON: the document type, the tax year, and what it looks like if it isn't an NOA. About 30 output tokens. Completeness and readability stay in plain code (decision row 25). So we need good **reading of small printed text** and **instruction following**, not long context or video.

## Small tier: the fast check on the Mac (32 GB)

| Model (exact Ollama tag) | Download | Origin | License | Why it's on the list |
| --- | --- | --- | --- | --- |
| `qwen2.5vl:7b` | 6.0 GB | Alibaba (China) | Apache 2.0 | The Build Plan's baseline; NVIDIA's own Spark playbook pulls it |
| `qwen3-vl:8b-instruct` | 6.2 GB | Alibaba (China) | Apache 2.0 | Newer generation, described as the strongest open OCR family on Ollama |
| `gemma4:12b-it-q4_K_M` | 8.0 GB | Google (US) | Apache 2.0 | Keeps a non-Chinese option open (Build Plan finding 16, procurement) |

## Large tier: the thorough check on the DGX Spark (128 GB)

| Model (exact Ollama tag) | Download | Origin | License | Note |
| --- | --- | --- | --- | --- |
| `qwen3-vl:32b-instruct` | 21 GB | Alibaba (China) | Apache 2.0 | Same size class as the plan's 32B, newer generation |
| `gemma4:31b-it-q4_K_M` | 20 GB | Google (US) | Apache 2.0 | Non-Chinese large option |
| `qwen2.5vl:72b` | 49 GB | Alibaba (China) | Qwen license (commercial use under 100M monthly users) | In the Build Plan; first in the cut order. At ~5 tokens/s on the Spark it costs the most slots |
| `qwen3.8:27b` | 18 GB | Alibaba (China) | Apache 2.0 | Newest Qwen with image input (Aug 2026); thinks by default at the highest effort, so only if `think: false` turns it off cleanly |

**Tag traps:** Ollama's plain `qwen3-vl:8b`, `qwen3-vl:32b` and `qwen3-vl:latest` are the *Thinking* versions, not Instruct. `gemma4:12b` and `gemma4:31b` default tags don't state their quantization (sizes are given as ranges).

## How the two families differ (technical)

| | Qwen2.5-VL / Qwen3-VL | Gemma 4 |
| --- | --- | --- |
| Image input | Vision encoder; image tokens grow with pixels (Qwen3-VL: 16-px patches, about one token per 32×32 px) | Fixed budgets of 70, 140, 280, 560 or 1120 tokens; each token averages a 3×3 group of patches |
| 12B-class design | Conventional vision encoder | **No vision encoder** in the 12B: image patches are projected straight into the language model. The 26B and 31B have a ~550M encoder |
| Tokens for our 1280-px page (measured, Ollama 0.40.13) | Qwen2.5-VL 7B: 1,612. Qwen3-VL 8B: 1,242 | 569 (on Ollama 0.33.0: 268) |
| Published document scores | Qwen3-VL 8B DocVQA 96.1 (third-party); Qwen3.8 27B OmniDocBench 1.5 overall 91.1 | OmniDocBench 1.5 text edit distance: 12B 0.164, 31B 0.131 (lower is better; Gemma 3 27B was 0.365). No DocVQA or OCRBench published |
| Thinking | Qwen3-VL: separate Instruct and Thinking models. Qwen3.8: on by default | Off unless asked; the 12B, 26B and 31B still emit an empty thinking block |

The two vendors publish different measures, so the published scores can't rank them. None of these benchmarks tests our hard case either: telling an NOA from a letter about NOAs. Our own test set decides (decision 51).

**Ollama version matters for Gemma.** Ollama before 0.34.1 gives Gemma 4 a fixed ~268 image tokens per page, about a fifth of Qwen3-VL's, which cost it a tax year on a sideways photo in the 20-item check. 0.34.1+ picks the budget from the image size ([ollama#15626](https://github.com/ollama/ollama/issues/15626)). The Mac runs 0.40.13 (decision 52); check the Spark's version before session 1.

## Mixture-of-experts options (not yet tested)

`gemma4:26b` (25.2B total, 3.8B active, 16–19 GB) and `qwen3-vl:30b-a3b-instruct` (30B total, ~3B active, 20 GB). Memory like a large model, compute like a 3–4B one, so they should be several times faster than the 32B models on the Spark's 273 GB/s, and they might fit on the Mac. They usually trail a dense model of the same size on quality. Worth a 20-item check on the Mac if a large model is needed and Spark time is short.

## Recommendation

1. **Mac comparison (600 test items each):** `qwen2.5vl:7b`, `qwen3-vl:8b-instruct`, `gemma4:12b-it-q4_K_M`, all on Ollama 0.40.13. **Result: `gemma4:12b-it-q4_K_M`** (decision 54), the only one that named the housing-office letters correctly, and the fastest. Details in [results.md](results.md).
2. **Spark session 1:** `qwen3-vl:32b-instruct` and `gemma4:31b-it-q4_K_M`. Drop the 72B unless both disappoint; that applies cut-order item 1 early and saves 2–4 slots.
3. Keep one Google model in each tier: if Qwen and Gemma tie on decision 51, Gemma is chosen (finding 16, decision 53).

## Not on the list, and why

- **Dedicated OCR models** (PaddleOCR-VL, GLM-OCR, olmOCR): top of the document-transcription benchmarks at under 1–7B parameters, but they transcribe text rather than answer "what document is this, which year". They could replace Tesseract inside the OCR rules backend later; worth a post-hackathon test.
- **Cloud-only models** on Ollama's list (marked "cloud"): they run on someone else's servers, which breaks the self-hosting rule.
- **Llama 3.2 Vision:** older; Llama 4's community license has use restrictions.

## Sources

- Ollama: [qwen3-vl](https://ollama.com/library/qwen3-vl) and [its tags](https://ollama.com/library/qwen3-vl/tags), [qwen2.5vl](https://ollama.com/library/qwen2.5vl), [gemma4](https://ollama.com/library/gemma4) and [its tags](https://ollama.com/library/gemma4/tags), [qwen3.8](https://ollama.com/library/qwen3.8), [vision models](https://ollama.com/search?c=vision), [issue #15626 (Gemma 4 image budget)](https://github.com/ollama/ollama/issues/15626)
- Model cards: [Gemma 4 31B](https://huggingface.co/google/gemma-4-31b-it) (license, sizes, encoder-free 12B, OmniDocBench), [Gemma vision docs](https://ai.google.dev/gemma/docs/capabilities/vision) (token budgets), [Qwen3-VL-8B](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct), [Qwen3-VL GitHub](https://github.com/QwenLM/Qwen3-VL) (patch size, pixel budgets), [Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B)
- [Qwen3-VL technical report](https://arxiv.org/pdf/2511.21631), [Qwen3-VL 4B vs 8B benchmarks (third-party)](https://codersera.com/blog/qwen3-vl-4b-vs-qwen3-vl-8b-benchmarks-vram-guide/amp/)
- [Best open-source OCR models 2026 (Roboflow)](https://blog.roboflow.com/best-open-source-ocr-models/), [Open-source VLMs 2026 (BentoML)](https://www.bentoml.com/blog/multimodal-ai-a-guide-to-open-source-vision-language-models), [Running vision models in Ollama, 2026](https://www.promptquorum.com/power-local-llm/ollama-vision-models-review)
