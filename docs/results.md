# Results

Evaluation numbers for the NOA checks. Updated 2026-10-31 (overnight).

## How to read these numbers

- **All results here are on synthetic data.** The generator and the rules were written by the same people (Claude, reviewed by Tabeen), so the synthetic set can share blind spots with the rules. These numbers show the pipeline works on documents like the ones we imagined. The real held-out set (runbook section 4) is the honest check, and it isn't done yet.
- **Development vs test** (decision 40). Thresholds and rules were tuned on the development set (`data/dev`, seed 2026). The numbers below come from the **test set** (`data/test`, seed 7331), generated after tuning ended and not used for any decision.
- **Upper bounds.** "1/283 (≤ 1.7%)" means 1 error in 283 items; given that sample size, the true rate could still be as high as 1.7% (exact one-sided 95% bound). A target like "under 2%" is only supported when the upper bound is under 2%.
- **Lower is better** in every error column.

The test set has 600 uploads:

| Dataset | Items | What it is |
| --- | --- | --- |
| synthetic_positive | 300 | NOAs and reassessments (2–4 pages, year confusers); 17 of them deliberately unreadable photos |
| hard_negative | 100 | Wrong-year NOAs, page-1-only, missing summary page, T4, T1, GST/HST and CCB notices, a GST/HST "Notice of assessment", a housing-office letter asking for an NOA |
| easy_negative | 200 | Blank pages, letters, invoices, non-document "photos" |

Each item has a single form: text PDF (176), scanned PDF (184), or phone photos (240). Results are reported per form, because text PDFs flatter every checker.

## Rules pipeline (text layer, else OCR): the baseline every model must beat

| Form | False rejections | Misses | Year errors | Latency p50 / p95 |
| --- | --- | --- | --- | --- |
| Text PDF | 0/102 = 0% (≤ 2.9%) | 0/74 = 0% (≤ 4.0%) | 0/121 = 0% (≤ 2.4%) | 7 ms / 10 ms |
| Scanned PDF | 0/103 = 0% (≤ 2.9%) | 0/81 = 0% (≤ 3.6%) | 0/119 = 0% (≤ 2.5%) | 1.2 s / 1.9 s |
| Phone photo | 1/78 = 1.3% (≤ 5.9%) | 0/162 = 0% (≤ 1.8%) | 5/115 = 4.3% (≤ 8.9%) | 0.6 s / 1.3 s |
| **All** | **1/283 = 0.4% (≤ 1.7%)** | **0/317 = 0% (≤ 0.9%)** | **5/355 = 1.4% (≤ 2.9%)** | 0.6 s / 1.7 s (max 2.4 s) |

Against the Feature Spec targets, on synthetic data:

| Metric | Target | Result | Met? |
| --- | --- | --- | --- |
| False-rejection rate (primary) | under 2% | 0.4%, upper bound 1.7% | Yes (synthetic) |
| Miss rate | under 2% | 0%, upper bound 0.9% | Yes (synthetic) |
| Tax-year accuracy | 99% or higher | 98.6% overall; **100% (350/350) on readable documents** | See below |
| Instant-check latency (p95) | 5–10 s | 1.7 s | Yes |

### What went wrong, item by item

- **The one false rejection** (positive-0347, a 4-page photo): OCR missed the whole summary table on page 2, so line 23600 wasn't found and the upload was called incomplete. The applicant would be asked for all pages; the caseworker can override.
- **The five year errors** were all photos *deliberately* made unreadable (heavy blur or darkness). No year was read on them, none was misread, and all five got the "unreadable, please retake" warning. On every readable NOA and reassessment the year was right, including the 220 items with year confusers (date issued years later, RRSP limit year, year-like street numbers).
- **Unreadable photos:** 25 of 26 deliberately degraded photos got the "unreadable" warning; the other one still got a warning (no misses).
- **Wrong message, right outcome:** 48 of 50 non-document "photos" got "we couldn't read this clearly" instead of "this doesn't look like an NOA". Still a warning, so not a miss, but the wording is off. The synthetic non-document images are blurry coloured shapes, unlike real photos; Tabeen's ~20 everyday photos will test this properly. The vision model labels most of them correctly (below).
- **Wrong label, fixed:** the housing-office letters were labelled "looks like a T1 income tax return", because they mention the "income tax and benefit return". The T1 label now requires "T1" itself. Found while inspecting test-set errors; it changes only the label in the message, not whether anyone is warned (verified by rerunning the test set).
- **Blank pages:** all 30 got "doesn't look like an NOA".

### OCR on everything (ocr_rules)

The same OCR pipeline applied to every upload, including text PDFs (rendered to images). Identical outcomes to the rules pipeline (1 false rejection, 0 misses, 5 year errors), so OCR alone would also work if a PDF's text layer couldn't be trusted; text PDFs just take 0.6 s instead of 7 ms.

## Vision model: qwen2.5vl:7b on the Mac

The Build Plan's baseline model (8.3B parameters, Q4_K_M, Ollama 0.33.0, page 1 resized to 1280 px). It reads page 1 for the type and the tax year; completeness and readability still come from the rules (decision 25). Same 600-item test set, one request at a time.

| Form | False rejections | Misses | Year errors | Latency p50 / p95 |
| --- | --- | --- | --- | --- |
| Text PDF | 0/102 (≤ 2.9%) | 0/74 (≤ 4.0%) | 0/121 (≤ 2.4%) | 6.4 s / 6.9 s |
| Scanned PDF | 0/103 (≤ 2.9%) | 0/81 (≤ 3.6%) | 0/119 (≤ 2.5%) | 7.4 s / 8.1 s |
| Phone photo | 1/78 (≤ 5.9%) | 0/162 (≤ 1.8%) | 8/115 (≤ 12.2%) | 7.2 s / 8.0 s |
| **All** | **1/283 (≤ 1.7%)** | **0/317 (≤ 0.9%)** | **8/355 (≤ 4.0%)** | **7.1 s / 8.0 s** |

Compared with the rules pipeline:

- **Same outcome on every item.** Both checkers warned exactly the same 600 applicants; the one false rejection is the same item (the completeness check comes from the rules in both).
- **Same year accuracy on readable documents** (350/350). The 8 year errors are all deliberately unreadable photos, where the model sometimes still guessed a year.
- **4–5 times slower:** p95 8.0 s against 1.7 s. Inside the 5–10 s target, but with no accuracy gained.
- **Better at "a photo of something else":** 38 of 50 non-document images were called "not an NOA" (the rules said "unreadable" for 48 of them). A better message, the same outcome.
- **Fooled by the agency letter:** all 10 housing-office letters asking the applicant for their NOA were classified as NOAs, **each with the model's self-reported confidence at 1.0**. The rules recognised them as not NOAs. The applicants were still warned ("tax year not found"), so no miss, but with the wrong message. This is Build Plan finding 9 in action: a model's own confidence isn't calibrated and must not drive decisions.

**By the Build Plan's rule** ("a model is used in the product only where it beats the rules on false rejections"), the 7B model doesn't earn a place in the fast check on synthetic data. The real photos may change that: photos are where the rules are weakest. For the thorough tier, the large model must at least fix the agency-letter mistake (a hard negative) to justify itself.

20-item benchmark on the dev set, run first as a sanity check (Build Plan: "20-image benchmark"):

| | False rejections | Misses | Year errors | Latency p50 / p95 |
| --- | --- | --- | --- | --- |
| qwen2.5vl:7b (Q4_K_M, Ollama 0.33.0) | 0/13 | 0/7 | 0/14 | 6.7 s / 7.4 s |

Twenty items can't support any rate (an upper bound of about 20%), only a sanity check: the model, the prompt and the JSON schema work end to end, and the latency fits the 5–10 s target. It labelled the non-document photo "not an NOA", which the rules don't.

## How the OCR got here (development set)

Photo false rejections on the dev set, as each fix went in (decision 42):

| Step | Photo false rejections |
| --- | --- |
| First full dev run (page flattening by brightness, first-guess thresholds) | 41/86 |
| Thresholds set from the measured data, read-best orientation, page-shape check | 19/86 |
| Page found by its edges (shadows no longer split it), tilt straightened, lighting evened out before OCR | 1/86 |

Text PDFs and scans had no errors from the start.

## Known limitations

1. **Synthetic only.** The real held-out set (10–20 of Tabeen's photos, counts only) is the honest check. Real phone photos have glare, curled paper, fingers and busy backgrounds that the generator doesn't make.
2. **Same author for generator and rules.** The rules were designed from CRA's public sample and one reassessment; the generator copies the same layout. A real NOA layout change would hit both.
3. **One reassessment sample.** Reassessment layout and wording come from a single public example.
4. **Non-document photos** are artificial (see above).
5. **Thresholds** (sharpness, brightness, confidence) were tuned on synthetic degradations; real cameras may need different values.

## Reproduce

```bash
uv run python -m lintel.generator --out data/test --seed 7331
uv run python -m lintel.evaluation run --manifest data/test/manifest.jsonl --backend rules \
  --workers 4 --out eval_results/test-rules.jsonl --report-out eval_results/test-rules.md
```

Full reports, with every breakdown, are in `eval_results/` (local, gitignored).
