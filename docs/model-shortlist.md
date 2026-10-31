# Vision-model shortlist (T9)

Researched 2026-10-31 from Ollama's library pages and third-party sources. **For Tabeen's approval**: no model beyond the Build Plan's 7B baseline is downloaded until he picks.

## What the model has to do

Look at page 1 only and answer in compact JSON: the document type, the tax year, and what it looks like if it isn't an NOA. About 30 output tokens. Completeness and readability stay in plain code (decision row 25). So we need good **reading of small printed text** and **instruction following**, not long context or video.

## Small tier: the fast check on the Mac (32 GB)

| Model (Ollama tag) | Download | Origin | License | Why it's on the list |
| --- | --- | --- | --- | --- |
| `qwen2.5vl:7b` | 6.0 GB | Alibaba (China) | Apache 2.0 (Build Plan, verified) | The Build Plan's baseline; NVIDIA's own Spark playbook pulls it |
| `qwen3-vl:8b` | 6.2 GB | Alibaba (China) | Apache 2.0 (aggregators; verify on the model card) | Newer generation, described as the strongest open OCR family on Ollama |
| `gemma4:12b` | 7.7–8.0 GB | Google (US) | Verify (the Ollama page doesn't say) | Keeps a non-Chinese option open (Build Plan finding 16, procurement) |

## Large tier: the thorough check on the DGX Spark (128 GB)

| Model (Ollama tag) | Download | Origin | License | Note |
| --- | --- | --- | --- | --- |
| `qwen3-vl:32b` | 21 GB | Alibaba (China) | Apache 2.0 (aggregators; verify) | Same size class as the plan's 32B, newer generation |
| `gemma4:31b` | 19–20 GB | Google (US) | Verify | Non-Chinese large option |
| `qwen2.5vl:72b` | 49 GB | Alibaba (China) | Qwen license (commercial use under 100M monthly users) | In the Build Plan; first in the cut order. At ~5 tokens/s on the Spark it costs the most slots |
| `qwen3.8:27b` | 18 GB | Alibaba (China) | Not stated; verify | Newest Qwen with image input (updated a month ago); unknown OCR quality |

## Recommendation

1. **Mac benchmark (20 items each):** `qwen2.5vl:7b`, `qwen3-vl:8b`, `gemma4:12b`. About 20 GB of downloads in total.
2. **Spark session 1:** `qwen3-vl:32b` and `gemma4:31b`. Drop the 72B unless both disappoint; that applies cut-order item 1 early and saves 2–4 slots.
3. Keep one Google model in each tier until the procurement question (finding 16) is answered.

## Not on the list, and why

- **Dedicated OCR models** (PaddleOCR-VL, GLM-OCR, olmOCR): top of the document-transcription benchmarks at under 1–7B parameters, but they transcribe text rather than answer "what document is this, which year". They could replace Tesseract inside the OCR rules backend later; worth a post-hackathon test.
- **Cloud-only models** on Ollama's list (marked "cloud"): they run on someone else's servers, which breaks the self-hosting rule.
- **Llama 3.2 Vision:** older; Llama 4's community license has use restrictions.

## To verify before relying on it

- The licenses marked "verify", on the official model cards.
- Whether Ollama downscales images enough to hurt small-text reading (Build Plan finding 14). Session 1 checks this.

## Sources

- [Ollama: qwen3-vl](https://ollama.com/library/qwen3-vl), [qwen2.5vl](https://ollama.com/library/qwen2.5vl), [gemma4](https://ollama.com/library/gemma4), [qwen3.8](https://ollama.com/library/qwen3.8), [vision models](https://ollama.com/search?c=vision)
- [Qwen3-VL license and sizes (aggregator)](https://docs.kanaries.net/articles/qwen3-vl), [Qwen3-VL 32B catalog](https://sdk.airefinery.accenture.com/distiller/model_catalog/LLMs/Qwen/Qwen3-VL-32B-Instruct/)
- [Best open-source OCR models 2026 (Roboflow)](https://blog.roboflow.com/best-open-source-ocr-models/), [Open-source VLMs 2026 (BentoML)](https://www.bentoml.com/blog/multimodal-ai-a-guide-to-open-source-vision-language-models)
- [Running vision models in Ollama, 2026](https://www.promptquorum.com/power-local-llm/ollama-vision-models-review)
