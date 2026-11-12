# Results

Evaluation numbers for the NOA checks. Updated 2026-11-02: the first real-camera photos (print pack), and the export paths.

**Frozen as v1 (decision 61).** The 600-item synthetic test set (seed 7331) and every result on it below are kept as they are. Fine-tuning comparisons use the new page-level test set ([dataset-v2-spec.md](dataset-v2-spec.md)), not this one.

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
- **Wrong message, right outcome:** 48 of 50 non-document "photos" got "we couldn't read this clearly" instead of "this doesn't look like an NOA". Still a warning, so not a miss, but the wording is off. The synthetic non-document images are blurry coloured shapes, unlike real photos; Tabeen's ~20 everyday photos will test this properly. The vision models label most of them correctly (below).
- **Wrong label, fixed:** the housing-office letters were labelled "looks like a T1 income tax return", because they mention the "income tax and benefit return". The T1 label now requires "T1" itself. Found while inspecting test-set errors; it changes only the label in the message, not whether anyone is warned (verified by rerunning the test set).
- **Blank pages:** all 30 got "doesn't look like an NOA".

### OCR on everything (ocr_rules)

The same OCR pipeline applied to every upload, including text PDFs (rendered to images). Identical outcomes to the rules pipeline (1 false rejection, 0 misses, 5 year errors), so OCR alone would also work if a PDF's text layer couldn't be trusted; text PDFs just take 0.6 s instead of 7 ms.

## Small vision models on the Mac: the comparison

Three models, each run separately on the same 600 test items (decision 48): `qwen2.5vl:7b` (the Build Plan's baseline), `qwen3-vl:8b-instruct` and `gemma4:12b-it-q4_K_M`. All at Q4_K_M with thinking off, on Ollama 0.40.13, with the same page-1 image (longest side 1280 px), the same prompt and JSON schema, and one request at a time on the 32 GB Mac. Each model reads page 1 for the type and the tax year; completeness and readability still come from the rules (decision 25). How the better model would be picked was agreed before the runs (decision 51).

| Checker | False rejections | Misses | Year errors | Latency p50 / p95 |
| --- | --- | --- | --- | --- |
| Rules pipeline (above) | 1/283 (≤ 1.7%) | 0/317 (≤ 0.9%) | 5/355 (≤ 2.9%) | 0.6 s / 1.7 s |
| qwen2.5vl:7b | 1/283 (≤ 1.7%) | 0/317 (≤ 0.9%) | 8/355 (≤ 4.0%) | 6.8 s / 7.7 s |
| qwen3-vl:8b-instruct | 1/283 (≤ 1.7%) | 2/317 (≤ 2.0%) | 7/355 (≤ 3.7%) | 6.6 s / 7.8 s |
| **gemma4:12b-it-q4_K_M** | 2/283 (≤ 2.2%) | 0/317 (≤ 0.9%) | 9/355 (≤ 4.4%) | **4.0 s / 6.4 s** |

Text PDFs and scans: no errors for any model, except Qwen3-VL's two misses (scanned letters, below). Every false rejection and year error is on a photo. p95 latency by form (text PDF / scan / photo): 7B 6.8 / 7.9 / 7.7 s, Qwen3-VL 6.6 / 8.0 / 7.6 s, Gemma 5.6 / 6.8 / 6.6 s.

**Did the checker name the document correctly?** This decides the applicant's message ("this looks like a T4", "we couldn't read this"), not whether they are warned. Readable items only; "unreadable" for a readable document counts as wrong.

| Kind | Rules | qwen2.5vl:7b | qwen3-vl:8b | gemma4:12b |
| --- | --- | --- | --- | --- |
| Housing-office letter asking for an NOA | 0/10 wrong | 10/10 (called an NOA) | 10/10 (called an NOA) | 0/10 |
| Blank page | 0/29 | 10/29 ("unreadable") | 24/29 ("unreadable") | 0/29 |
| Letter | 0/59 | 4/59 ("unreadable") | 0/59 | 0/59 |
| Non-document photo | 48/50 ("unreadable") | 5/50 ("unreadable") | 8/50 ("unreadable") | 3/50 ("unreadable") |
| Page 1 only | 0/15 | 0/15 | 0/15 | 1/15 ("another CRA document") |
| Every other kind (411 items: NOAs, wrong years, T4, T1, GST/HST, CCB, invoices, missing page) | 0 | 0 | 0 | 0 |

### Which small model (decision 51)

1. **False rejections:** Qwen3-VL 1, Gemma 2. A difference of one: a tie.
2. **Misses:** Qwen3-VL 2, Gemma 0. A difference of two: a tie, by the rule as agreed.
3. **Housing-office letters:** Qwen3-VL called all 10 an NOA; Gemma named all 10 correctly. **Gemma wins.**

**The small model is `gemma4:12b-it-q4_K_M`** (decision 54). It is also the fastest of the three. Rules 4 and 5 weren't needed, and neither was the tie-break by origin (decision 53), which would also have picked Gemma.

### Each error, item by item

- **The shared false rejection** (positive-0347): the same item for every checker, because completeness comes from the rules (OCR missed page 2's summary table; see the rules section).
- **Gemma's second false rejection** (positive-0351, a reassessment photographed sideways, with a "date issued" years after the tax year): Gemma read the tax year as 2021. It is 2023, and OCR read 2023 on both pages, but the model's year is the one used, so the applicant was told the year is wrong. The rules and both Qwen models got it right. This is Gemma's only year error on a readable document (349/350; the others 350/350).
- **Qwen3-VL's two misses** (agency-letter-0167 and -0313, scanned): the model called each letter a 2025 NOA (the year the letter asks for). The completeness check found no NOA page in a one-page letter and returned "can't tell" rather than "incomplete", so nothing stopped it. The 7B also called these letters NOAs but found no year, so its applicants were warned. A possible fix is logged for Tabeen (decision 55). It would not change the pick: Qwen3-VL's misses would drop to 0 (still a tie on rule 2), and rule 3 is unchanged.
- **The other year errors** are all on deliberately unreadable photos, where a model sometimes still guesses a year. Those applicants were warned anyway ("unreadable").

### Against the rules pipeline

- **No small model beats the rules on false rejections**, the Build Plan's condition for putting a model in the product. On synthetic data, the fast check stays the rules pipeline (decision 43). Gemma and the rules agree on 599 of 600 outcomes; the one difference is positive-0351, where the rules were right.
- **Where Gemma is better is the message:** 47 of 50 non-document photos called "not an NOA", where the rules say "we couldn't read this" for 48. Tabeen's everyday photos and the real held-out set will show whether that holds for real photos.
- **For the two-tier design** (Build Plan finding 17: the thorough tier survives only if the large model beats the small one on hard negatives): on the synthetic hard negatives Gemma has no misses and names 97 of the 98 readable ones correctly, so a large model has almost nothing left to beat there. The Spark comparison will need the real photos, or harder negatives, to show a difference.
- **The 7B and Qwen3-VL were fooled by the housing-office letter with near-certain self-reported confidence** (the 7B 1.0 on all ten; Qwen3-VL 0.98 on nine, 1.0 on one). Build Plan finding 9 in action: a model's own confidence isn't calibrated and never drives a decision here.

### Fairness checks

- **Ollama version.** The first 7B run used Ollama 0.33.0, which gave Gemma 4 a fixed ~268 image tokens per page; all three models were rerun on 0.40.13, where Gemma gets 569 for the same page (decision 52). The 7B's outcomes and years were identical on both versions, item for item; 8 type labels changed. The 0.33.0 results are in `eval_results/ollama-0.33/`.
- **Latency.** Steady through each run (medians of each block of 50 items: 7B 6.2–7.4 s, Qwen3-VL 6.0–6.9 s, Gemma 3.7–4.8 s), so the laptop's heat didn't slow the later runs. Each run's first item includes loading the model (10.6–12.9 s). Apart from those, the slowest check was 10.2 s (Gemma), 9.2 s (Qwen3-VL), under 9 s (7B).

20-item benchmark on the dev set, run first on Ollama 0.40.13 as a sanity check (Build Plan: "20-image benchmark"):

| | False rejections | Misses | Year errors | Latency p50 / p95 |
| --- | --- | --- | --- | --- |
| qwen2.5vl:7b | 0/13 | 0/7 | 0/14 | 6.3 s / 7.2 s |
| qwen3-vl:8b-instruct | 0/13 | 0/7 | 0/14 | 5.7 s / 6.5 s |
| gemma4:12b-it-q4_K_M | 0/13 | 0/7 | 0/14 | 3.7 s / 6.4 s |

Twenty items can't support any rate (an upper bound of about 20%). They only show that each model, the prompt and the JSON schema work end to end.

## Gemma 4 E4B, zero-shot: the fine-tuning fallback's baseline (Nov 2)

`gemma4:e4b-it-q4_K_M` (7.5B parameters as Ollama reports them, Q4_K_M) is the fallback if the 12B can't be fine-tuned on images (decision 60). Run like the other three: the same 600 test items (v1), one request at a time, thinking off, Ollama 0.40.13, page 1 at 1280 px.

| Checker | False rejections | Misses | Year errors | Latency p50 / p95 |
| --- | --- | --- | --- | --- |
| gemma4:12b-it-q4_K_M (above) | 2/283 (≤ 2.2%) | 0/317 (≤ 0.9%) | 9/355 (≤ 4.4%) | 4.0 s / 6.4 s |
| **gemma4:e4b-it-q4_K_M** | 1/283 (≤ 1.7%) | **4/317 (≤ 2.9%)** | 7/355 (≤ 3.7%) | **2.5 s / 3.5 s** |

- **The false rejection** is positive-0347, the one every checker shares (OCR missed page 2's summary table).
- **The four misses are all housing-office letters**, called a 2025 NOA (three text PDFs, one scan). The page check found no NOA page and returned "can't tell", so nothing stopped them: the same gap as Qwen3-VL's two misses (decision 55). E4B named all 10 housing-office letters as NOAs, like both Qwen models; the 12B named all 10 correctly. It also called 2 of the 5 GST/HST "Notice of assessment" look-alikes NOAs (they were warned for other reasons).
- **Tax year:** right on all 350 readable NOAs. All 7 year errors are on deliberately unreadable photos, and every one of those got the "unreadable" warning.
- **Speed:** the fastest model tested, 1.6 to 1.8 times faster than the 12B. Steady through the run (block medians 2.2–2.6 s); the first item, which loads the model, took 10.7 s.
- **By decision 51 it would lose to the 12B:** a tie on false rejections (1 against 2), but 4 misses against 0 is not a tie. As a base for fine-tuning, that's the gap training has to close: housing-office letters and the look-alike notice.

## Real camera: print pack, batch 1 (Nov 2)

Tabeen printed the print pack (16 synthetic, stamped documents, 36 pages; decision 56) and photographed every page with an iPhone 16: lamp light at night and daylight, strong shadows, angles, hand-held, pages lying on other pages, two sideways; carpet, wood and bedding behind. Synthetic documents, but a real camera, real paper and real light.

| Checker | Real NOAs wrongly warned | Wrong documents let through |
| --- | --- | --- |
| Rules pipeline | **7/11** | 0/5 |
| gemma4:12b-it-q4_K_M | **3/11** | 0/5 |

Eleven NOAs are far too few for a rate; these numbers show a direction, and it is a strong one.

**Rerun the same night (photo demo pack, decision 67):** the rules gave exactly the same results; Gemma again wrongly warned 3 of 11, but this time let one wrong document through: the page-1-only notice (P13). It read the year right (it had read 2023 before, which earned a warning), and the page check couldn't tell that pages were missing, so nothing warned. That's the decision-55 gap, and a reminder that a model's answer on a hard photo can change between runs. The Nov 7 rebuild (adding the invoice G01, decision 75) flipped it back: P13 read as 2023 again and warned, so Gemma let 0 of 6 wrong documents through; the rules were unchanged.

- **The synthetic photos are too easy.** The rules wrongly warned 1 of 78 synthetic NOA photos, but 7 of 11 real ones. On real photos the OCR reads too little of the page, so pages aren't recognised as NOA pages: "not an NOA" (3), "pages missing" (3), "tax year not found" (1). Reading the photos at full resolution instead of 2,200 px (an experiment, not adopted) changed which documents failed but not how many (6/11), so resolution alone isn't the cause.
- **Gemma read the type and the year right on all 11 NOAs.** Its 3 false rejections all come from the page check, which uses the rules' OCR ("pages missing"). It misread the year on the page-1-only document (2023 for 2025); that upload was warned anyway.
- **On real photos the vision model beats the rules on false rejections** (3 against 7), the Build Plan's condition for putting a model in the product. A bigger real-camera test is needed before changing decision 43.
- **Decision 55, with real data:** on P06, P07 and P08 the OCR found no NOA page at all, and Gemma rightly passed all three. Option A (warn when plain code finds no NOA page) would have wrongly warned all three.
- **This batch is now used for fixing** (decision 57): it is no longer an honest test. A second batch, from a new pack, is the honest test after the fixes.

## gemma3:4b, the Spark's only image model, measured on the Mac first (Nov 3)

The Spark offers one model that reads images, `gemma3:4b` (decision 70). The same model from the Ollama library (Q4_K_M) ran on the Mac through the session 2 kit (`spark/s2/ask.py`, then `score.py`): the same test set, the app's prompt and settings, the same rules part.

### Accuracy: the 4B against the 12B (the gap, reported on its own; decision 71)

Scored under the rules as of Nov 3: a year outside 1990–2099 on a page the model calls not a notice is ignored (decision 72), and an NOA seen by the model only passes with a caseworker flag (decision 55). Rules part on the Mac, Tesseract 5.5.4.

| Checker | False rejections | Misses | Year errors | Failed checks |
| --- | --- | --- | --- | --- |
| gemma4:12b-it-q4_K_M (above) | 2/283 (≤ 2.2%) | 0/317 (≤ 0.9%) | 9/355 (≤ 4.4%) | 0 |
| gemma3:4b | 3/283 (≤ 2.7%) | **7/317 (≤ 4.1%)** | 10/355 (≤ 4.7%) | 0 |
| gemma3:4b, before decision 72 | 3/283 (≤ 2.7%) | 39/317 (≤ 15.8%) | 10/355 (≤ 4.7%) | 32 |

- **Re-scored under decision 72.** On 32 easy negatives (21 letters, 11 invoices) the model gave a year from 1971 to 1989, calling 31 of them another tax-agency document. The strict rule rejected each whole answer, and a failed check never warns the applicant, so all 32 were misses. Now the year is dropped and they get their "not an NOA" warning. Every other stored result was checked: no other model ever gave a year out of range, so their numbers stand.
- **The 7 misses left are look-alikes it called NOAs:** 5 of the 10 housing-office letters asking for an NOA and 2 GST/HST "Notice of assessment" look-alikes. All 7 now carry the caseworker flag (`model_only_noa`), since plain code found no NOA page on them. In all, `gemma3:4b` called 21 look-alikes NOAs; the other 14 got a warning for another reason (a wrong or missing year). (This is the Mac's recording. The Spark's, on Nov 4, called 20 look-alikes NOAs: the same pages except `t1-0424`. The second opinion in session 3 was asked about those 20.)
- **Quality signals per model** (decisions 55 and 72; from the stored results):

| Model | Years out of range | NOA by the model only (flagged) | of which real notices |
| --- | --- | --- | --- |
| gemma4:12b-it-q4_K_M | 0 | 5 | 5 |
| gemma4:e4b-it-q4_K_M | 0 | 17 | 5 |
| qwen3-vl:8b-instruct | 0 | 14 | 4 |
| qwen2.5vl:7b | 0 | 14 | 4 |
| gemma3:4b | 32 (all ignored) | 23 | 4 |

  A flag on a real notice is the case option C was chosen for: the OCR missed the NOA page and the model was right.
- **Printed photos (batch 1):** 3 of 11 NOAs wrongly warned (the same as Gemma 4 12B), the GST/HST look-alike (P16) let through, 1 year error. No years out of range; 6 flagged, 4 of them real notices.
- So `gemma3:4b` is weaker than Gemma 4 12B on look-alikes: 7 against 0 let through, with the same false rejections.

### Speed with several users on the Mac: the throughput baseline (decision 71)

`spark/s2/load.py`, gemma3:4b, Ollama 0.40.13, a different page for every request, each level measured twice (two rounds); ranges are lowest to highest. The setting that matters is how many requests Ollama works on at once (`OLLAMA_NUM_PARALLEL`). Its default is 1, and the first Mac run (Nov 3, one round) used it.

| Requests at once | Ollama default (1 at a time) | Ollama 4 at a time, 4,096-token context each | Ollama 16 at a time, 4,096-token context each |
| --- | --- | --- | --- |
| 1 | 19.4–25.0 pages/min, 2.4–3.1 s | 22.5–25.5 pages/min, 2.4–2.7 s | 16.9–24.7 pages/min, 2.4–2.8 s |
| 4 | 18.2–25.2, 9.4–12.9 s | 27.7–30.1, 7.8–8.6 s | 22.1–27.1, 8.9–11.2 s |
| 8 | 18.0–24.8, 19.2–25.8 s | 25.4–29.4, 16.0–19.1 s | 23.0–28.2, 16.6–20.2 s |
| 16 | 19.3–23.5, 39.0–49.9 s | 26.7–28.5, 33.4–35.7 s | 23.8–26.8, 36.2–40.4 s |

Seconds are the median wait per page. No errors in any run.

- **The Mac tops out at about 28–30 pages a minute,** with Ollama working on 4 requests at once: about a fifth more than one at a time. Letting it take 16 at once doesn't add more. With 16 people at once, each waits about 35 seconds.
- **Ollama's own context size matters on 32 GB.** Left to choose (32,768 tokens per request), 16 at a time reserved a 524,288-token context, and the Mac slowed to 8–19 pages a minute (2 rounds). With 4,096 tokens per request (a request uses under 1,000) it behaved. That run isn't in the table.
- **Round 2 was slower than round 1 in every run:** most likely the Mac heating up. In the default run, Claude's own lint and test runs also overlapped round 2. That's why each level is reported as a range. Over all levels together (sustained throughput, `load.py`'s round-by-round lines):

| Ollama setting | Round 1 | Round 2 | Change |
| --- | --- | --- | --- |
| Default (1 at a time) | 24.2 pages/min | 18.8 | −22% |
| 4 at a time, 4,096-token context | 28.5 | 25.9 | −9% |
| 16 at a time, 4,096-token context | 26.9 | 22.3 | −17% |
| 16 at a time, Ollama's own context | 16.7 | 12.1 | −28% |
- **The context is now set by each request** (`num_ctx` 4,096 in the app's settings; decision 71, Nov 4 review), so the Spark runs the same way whatever its server is set to. Checked on the Mac with Ollama 4 at a time and no server-side context setting: 29.6–29.9 pages a minute at 4 at once, 28.7–29.1 at 16 (median wait 32.5–33.2 s), the same as the server-side setting above; round 2 lost only 1%. On 40 pages the answers kept the same document type on all 40 and the same tax year on all 24 notices; two non-document photos got a different (ignored) year and description.
- The Spark's numbers come from session 2 (decision 71): next section.

## The Spark, session 2 (Nov 4)

gemma3:4b through Open WebUI's Ollama passthrough, the only access students get. Ollama 0.40.13, as on the Mac, and the same model file (digest `68ceab7e468a31c9…`, a full match). Synthetic pages stamped SPECIMEN only. The second opinion (A3) didn't run in this session; it ran in session 3 (below). Results in `eval_results/spark-s2/` (gitignored).

### Speed (A1, `load.py`, two rounds)

| Requests at once | Spark (Ollama's automatic setting) | Mac, Ollama default | Mac at its best (4 at a time, 4,096-token context) |
| --- | --- | --- | --- |
| 1 | 48.6–48.7 pages/min, 1.22–1.24 s | 19.4–25.0, 2.4–3.1 s | 22.5–25.5, 2.4–2.7 s |
| 4 | 49.0–50.0, 4.73–4.83 s | 18.2–25.2, 9.4–12.9 s | 27.7–30.1, 7.8–8.6 s |
| 8 | 49.1–49.9, 9.55–9.73 s | 18.0–24.8, 19.2–25.8 s | 25.4–29.4, 16.0–19.1 s |
| 16 | 48.9–49.0, 19.44–19.48 s | 19.3–23.5, 39.0–49.9 s | 26.7–28.5, 33.4–35.7 s |

Seconds are the median wait per page. No errors. Warm-up 5.3 s. Round by round: 49.3, then 48.9 pages a minute (−1%).

- **Per page, about twice the Mac:** 1.22–1.24 s against 2.4–2.7 s; about 49 pages a minute against 28–30 at the Mac's best.
- **It doesn't grow with more requests at once:** about 49 pages a minute at every level, and each request waits about 1.22 s for every request ahead of it. 16 at once against 1 at once: 1.00×. Under the proposed slide rule (at least 2×; not yet approved), that's version B.
- **16 at once:** each page waits about 19.5 s, against about 35 s on the Mac at its best.
- **Steady:** round 2 lost 1% (the Mac: 9% at its best).
- **Why it doesn't grow, not settled.** The organizer says the server is left at Ollama's automatic setting and expects 4 at a time. Measured, it behaved as one at a time. The Mac, on the same Ollama version with the setting left unset, also worked on one at a time (the default column), so the simplest reading is that the automatic setting gives one at a time here too. Not confirmed: the value in Ollama's log wasn't checked (reading the journal needs the `adm` group), and Open WebUI's passthrough in between wasn't ruled out.
- The passthrough answered `/api/ps` with an HTTP error, so the runner and the loaded model's size weren't recorded.

### Answers (A2, `ask.py`, scored on the Mac with `score.py`)

All 616 pages answered, no errors, 4.9 s median wait at 4 at a time (the Mac's recording on Nov 3, at Ollama's default: 10.0 s). Scored exactly like the Mac's recording: the rules part runs on the Mac (Tesseract 5.5.4), and only the model's answers differ.

| Set | Machine | False rejections | Misses | Year errors | Check failed |
| --- | --- | --- | --- | --- | --- |
| Test (600) | Mac | 3/283 = 1.1% | 7/317 = 2.2% | 10/355 = 2.8% | 0 |
| Test (600) | Spark | 3/283 = 1.1% | 8/317 = 2.5% | 10/355 = 2.8% | 0 |
| Print (16) | Mac | 3/11 | 1/5 | 1/13 | 0 |
| Print (16) | Spark | 3/11 | 1/5 | 1/13 | 0 |

- **Same model file, same settings, slightly different answers:** the answer text is identical on 536 of 616 pages, the document type on 597, the tax year on 588. The Mac's recording predates the per-request context, but on the Mac that setting changed no type or year on 40 pages, so the differences are most likely the hardware's arithmetic (temperature 0 still flips close calls).
- **What the applicant sees changed on 1 page of 616:** `agency-letter-0124`, a look-alike letter both machines called an NOA. The Mac read 2024 and warned (wrong year); the Spark read 2025 and didn't. A different result in 45 items, but the same applicant warning in the other 615.
- **All 8 Spark misses carry the caseworker flag** (`model_only_noa`), as all 7 on the Mac do: six look-alike letters and two GST/HST notices.
- Years outside 1990–2099: 32 on pages called not a notice (ignored), none on notices, as on the Mac.

### The app on the Spark (B): Tesseract didn't install

The organizer allowed it (Q1). The Python packages installed, but Tesseract didn't: `apt-get download` picked Ubuntu Pro's security build of `tesseract-ocr` and `libtesseract5` (`5.3.4-1ubuntu0.1~esm1`, from `esm.ubuntu.com`), which needs credentials only the administrator can read (401 Unauthorized). The other eight packages downloaded. `setup_app.sh` then printed "none" under missing libraries because the program wasn't there to check, and the app's own check failed (`TesseractNotFoundError`). So the app ran without OCR: text PDFs could be read, photos and scans couldn't.

Fixed on the spot (11:00 to 11:40): the two packages downloaded by version from the regular archive, which is what `setup_app.sh` now does. The rerun's log: Tesseract 5.3.4 with `eng` and `osd`, no missing libraries, "app imports: OK" (`eval_results/spark-s2/rerun/`). The first batch sort failed because the app had been started with a key the server rejected (401; a capital S where the key starts `sk-`). With a fresh key, the whole app ran on the Spark: upload, page sorting by gemma3:4b on the Spark, the checks with the Spark's Tesseract 5.3.4 (763 to 1,290 ms a page), the caseworker view, the audit log.

**The photo batch (10 photos of the print pack, `demo/photos/batch`), sorted by gemma3:4b on the Spark** (from Tabeen's screen photos):

| Document | Should go to | gemma3:4b on the Spark |
| --- | --- | --- |
| P01, 2024 NOA, 2 pages | A | page 2 → A; page 1 read as tax year 2004 → don't use (the Mac's gemma3:4b read the same photo as 2004) ✗ |
| P02, 2025 NOA, 3 pages | B | all three → B, as three one-page documents (split) ✗ |
| P12, 2023 NOA (wrong year), 2 pages | wrong year | 2023, both pages → don't use ✓ |
| P14, T4 slip | not needed | another tax-agency document → don't use ✓ |
| P15, housing-office letter | not needed | NOA 2025 → B ✗ |
| P16, GST/HST notice | not needed | NOA 2023 → don't use (right outcome, wrong reason) |

After confirming, each document was checked as it was added:
- **The check caught the sorter's mistake:** the letter got "This doesn't look like a Notice of Assessment" (applicant) and "Not an NOA" (caseworker).
- **Slot A:** "pages missing", correctly, since page 1 was dropped.
- **Slot B: a bug in confirming.** Four documents went to one slot, uploaded one after another, and a slot keeps only the newest as current. So the letter became Slot B's current document, P02's three pages went to "earlier uploads", and P02's pages 2 and 3, each checked alone, told the applicant "doesn't look like an NOA". The rule was written for an NOA and its reassessment in one slot (`batch.propose_slot`, `confirm_batch`), not for one document split into pieces. The fix is Tabeen's call (core logic).

### The organizer's answers (Nov 4, as Tabeen relayed them)

- **Q1, Python packages and Tesseract in the home folder:** yes.
- **Q5, `OLLAMA_NUM_PARALLEL`:** "auto-selected, typically 4 (drops to 1 if memory is limited). With 128GB, expect 4."
- **Q5, `OLLAMA_MAX_LOADED_MODELS`:** "3 (3 × the one GPU), as long as the models fit in memory." So gemma3:4b and qwen3:32b can stay loaded together.
- **Follow-up, the `--parallel` value in Ollama's log:** not checked.
- Q2 (files kept until Nov 12), Q3 (same account and models on Nov 12, projector), Q4 (how Spark use is judged), Q6 (other users during the slot), Q7 (qwen3:32b for up to 50 minutes): not recorded yet.

## Batch sorting on photos: why documents were sorted wrongly, and the fix (Nov 8, decision 76)

On the Spark (Nov 4) and the Mac (Nov 7), gemma3:4b sorted the photo batch badly: P02 split into one-page documents, the housing office's letter proposed for Slot B, P01's page 1 read as 2004. Every page of print batch 1 (16 documents, 36 photographed pages; the development set) was labelled by the rules, gemma3:4b and Gemma 4 12B, and compared with the generator's answers.

What went wrong, page by page:

| | Rules (OCR) | gemma3:4b |
| --- | --- | --- |
| Later NOA pages called "page 1" | 0 of 20 | **17 of 20**: grouping splits a notice at a second page 1, so the notices fell apart |
| "Page N" read | 17 of 36, all right | not asked; once asked, **36 of 36 right** |
| Tax year read (31 NOA pages print one) | 18, all right | 2 wrong (P01 page 1: 2004, probably the street number; P04 page 3: 2023) |
| Look-alikes | T4 and GST/HST notice recognised by name; the letter "other" (now recognised as a letter) | the letter and the GST/HST notice called NOAs |
| NOA pages missed | 13 of 33 (OCR on photos) | 3: P02's page 3 and both "More information" pages, called "another tax-agency document" |

The two fail in different places: the rules are exact when OCR reads something and miss a lot; the model sees every page but guesses. The fix, in plain code:
1. The model also answers `page_number`, and a page's role follows from it.
2. A new page classifier, `rules+vlm:<model>`, runs both on every page and merges them (`pages.merge_page`): a document the rules recognised by name wins (a T4, a GST/HST notice, and now a letter: "Dear" with "Sincerely" or "Regards"); then NOA signs from either; then the model. The rules' "Page N" and year go before the model's.
3. Grouping: the "More information" page joins when a model calls it another tax document (unless the rules recognised it), and page numbers that run on keep a notice together even when its years disagree.
4. A document's year is the year on most of its pages, a year the rules read counting twice; a tie goes to the applicant ("We read different tax years on its pages").

Documents sorted right (whole, and into the right slot or the right reason for none), the real code on all 16 documents in two batches:

| Page labels | Before | After |
| --- | --- | --- |
| Rules | 6 of 16 | 6 of 16 |
| gemma3:4b | 3 of 16 | 13 of 16 (P01: years differ; P15 and P16 taken for NOAs) |
| **Rules + gemma3:4b** (the demo, `run_app.sh`) | — | **16 of 16** |
| Gemma 4 12B | 11 of 16 | 15 of 16 (P13: year read as 2023) |
| Rules + Gemma 4 12B | — | 15 of 16 (the same P13) |

"Before" for the models comes from replaying their saved page answers through the old grouping. **These are development-set numbers:** the changes were made looking at these pages, so they flatter. Batch 2 is the honest test (decision 57): its photos are scored before anyone looks at them, with this code frozen first. Times aren't compared here: Ollama reuses recently seen pages, so back-to-back runs on the same photos get faster.

## The Spark, session 3 (Nov 10)

The last Spark session; there is no more access before Nov 12. The kit was the Nov 9 build (`ad09507`): 13 batch files, optional slots, drag and drop. Synthetic SPECIMEN documents only, and every applicant name was invented. Results in `eval_results/spark-s3/` (gitignored): today's second-opinion files, plus Nov 4's, which match `eval_results/spark-s2/` byte for byte (SHA-256; `setup-app.txt` matches the rerun's copy, the later of Nov 4's two).

### The batch demo

Northbrook Housing Office, one adult, all 13 files from `demo/photos/batch`, sorted by `rules+vlm:gemma3:4b` with the Spark's Tesseract 5.3.4. One run. The table matched the Mac's of Nov 9 (same commit, Tesseract 5.5.4) on all 9 rows, in the same order:

| Document | What the table said | Use for |
| --- | --- | --- |
| P01, NOA 2024, 2 photos | Notice of Assessment, tax year 2024 | Slot A: tax year 2024 |
| P02, NOA 2025, 3 photos | Notice of Assessment, tax year 2025 | Slot B: tax year 2025 |
| G02, Proof of Income Statement (PDF) | Proof of Income Statement | Proof of Income Statement |
| P12, NOA 2023 | "This application needs tax years 2024 and 2025." | Don't use |
| P14 T4 slip, P15 letter, P16 GST/HST notice | each "Not part of this application" | Don't use |
| G01, invoice (PDF) | Not a Notice of Assessment, "Not recognised" | Don't use |
| D01, P02's page 2 under another name | Notice of Assessment, tax year 2025, "Duplicate" | Don't use |

"We found 9 documents", and the button said "Add 3 documents". Screenshots: [the top of the table](screens/spark-2026-11-10/batch-table-top.png) and [the tagged rows](screens/spark-2026-11-10/batch-table-tagged.png) (P12's row falls between the two).

- **Sort time:** about 28 s (± 1 s) from clicking Sort to the table, measured on the screen recording of a later run (the John Y application). The Mac on Nov 9 took 15 s. One run each, so no speed claim; why the Spark took longer isn't known.
- **After "Add 3 documents":** Slots A and B said "Needs attention" (the known "Some pages seem to be missing" warning on photos, progress.md Nov 8), the Proof of Income Statement said "Received", and 2 of 2 required documents were uploaded.
- A Mac run of the same files that morning is left out: it ran old code (progress.md, Nov 11).

### The caseworker side

Checked on a second application (the Mark K one; the first was deleted by the sign-in fix, progress.md Nov 10). [The optional documents](screens/spark-2026-11-10/caseworker-optional-documents.png): the Proof of Income Statement "optional, not checked automatically", badge "Not checked"; the ID or status document "Nothing uploaded yet." As designed (decision 78). Also [Slot A's check](screens/spark-2026-11-10/caseworker-slot-a-check.png) and [the audit log](screens/spark-2026-11-10/caseworker-audit-log.png).

Three oddities, explained on Nov 11 (no code changed):
- **a) Slot A: "Pages: 2 received; NOA pages: 2" next to "File also contains non-NOA pages".** A misleading label, not a contradiction. "NOA pages" lists *which* pages the rules recognised (`noa_pages.join(', ')` in `CheckDetails.tsx`), not how many: "NOA pages: 2" means page 2 only. The check after confirming is the fast check: the rules alone ("rules · OCR and rules"), which read the joined photos again without the sorter's page labels. Their OCR didn't recognise P01's page 1. So page 1 seemed missing ("pages missing", the applicant's warning), and one of the two pages wasn't an NOA page (`extra_pages`, caseworker only). The Mac gives the same: `noa_pages [2]`, both issues.
- **b) Slot B: "3 received; NOA pages: 1".** The same cause: the Spark's rules recognised page 1 of 3. The Mac's recognise pages 1 and 3, with the same two issues; the difference is most likely Tesseract 5.3.4 against 5.5.4 (unconfirmed).
- **c) Audit log, `batch_confirmed`: document 0 recorded as `"type":"other_cra","tax_year":1999`.** Document 0 is G01, the invoice (documents are numbered in file-name order, the duplicate last). The audit keeps each document's labels from the sorter (`doc_type`, `tax_year`), and for G01 those are gemma3:4b's: it gives a page that isn't an NOA the nearest type on its list (decision 75), and 1999 is the invoice's own date (`Date: 1999-11-21`, made up by the generator; decision 72 keeps years from 1990 to 2099). The applicant saw "Not recognised", which the audit doesn't record. The Mac's sort of the same files stored the same label.
- **Possible fixes, Tabeen's call:** say "recognised as NOA: page 2" instead of "NOA pages: 2"; after a batch, check the joined pages with the sorter's page labels instead of reading them again (this would also stop the "pages missing" warning on P01 and P02); in the audit, record the reason the applicant saw (`unmatched`), or no year on a document that isn't a notice.

### Second opinion: qwen3:32b on page text (A3)

qwen3:32b (32.8B parameters, Q4_K_M, a 20.2 GB file, 40,960-token context) on the same Ollama 0.40.13 through the passthrough. Two workers, seed 7, thinking off, from 11:12:17 to 11:38:21 (about 26 minutes; the 50-minute cap wasn't reached). It read page 1's text as the rules read it on the Mac (text layer, else Tesseract 5.5.4), with "specimen" taken out (decision 71 (g)), for every page gemma3:4b called a notice in the Spark's Nov 4 answers: 387 pages. **Recounted on the Mac from the generator's labels, not from `second.py`'s summary: every number matches the Spark's log.**

| Pages gemma3:4b called a notice | Asked | qwen3:32b would flag for a caseworker | What qwen3:32b said |
| --- | --- | --- | --- |
| Look-alikes | 20 | **20** | other 11, other_cra 9 |
| Real notices | 367 | **10** | accepted: noa 271, reassessment 86; flagged: unreadable 9, other 1 |

- **Look-alikes:** 10 housing-office letters and 1 printed one, 5 GST/HST "Notice of assessment" look-alikes and 1 printed one, 3 T1 returns. All 11 housing-office letters (the decision-55 gap) came back "other".
- **Real notices:** 299 clean, 11 printed, 30 wrong-year and 1 printed, 15 page-1-only and 1 printed, 10 missing a middle page.
- **The 10 doubts follow thin text, not misreadings:** all 10 are photos (7 blurred synthetic photos; the printed P01, P08 and P13). Their prompts were 237 to 317 tokens long, against 333 to 458 for the 357 accepted. The prompt wrapper is the same for every page, so the difference is how much text OCR got.
- **95% intervals (Clopper-Pearson), for scale only:** 20/20 → 83.2–100%; 10/367 → 1.3–5.0%. Report counts: synthetic pages only, and few look-alikes.
- Errors 0; answers that reasoned first 0. Median 8.1 s per request (95th percentile 8.2 s); 52.1 minutes summed over the two workers.
- **Not in the app.** A doubt would only ever add a caseworker flag (`decide.add_second_opinion`, decision 71 (h)), and so far that rule runs in scoring only. `score.py --second` hasn't been run on these answers yet.
- **Slide line (draft):** "A 32B text model on the Spark flagged all 20 look-alikes the 4B vision model let through, including the 11 housing-office letters, and doubted 10 of 367 real notices, all photos with thin OCR text."

### The organizer's answers (Nov 10, as Tabeen relayed them)

- **3 minutes is the whole slot** per person or team, as a video or a presentation. Tabeen labelled the first answer Q2; it answers Q3, the projector question (mapping unconfirmed).
- **Q3:** no live demo from the Spark on Nov 12.
- **Q4, how the judges score Spark use:** "not sure". Still open.
- **Q6, others on the Spark during the slots:** "no" (whether this came from the organizer: unconfirmed).
- **Q7, qwen3:32b for up to 50 minutes:** not asked as such; A3 ran 26 minutes with nobody else present.
- **The `--parallel` follow-up:** no answer recorded.
- **Q2, files kept until Nov 12:** moot, with no sessions left. Observed: kept from Nov 4 to Nov 10.

## Export paths: does the model survive the trip back to the Mac? (Nov 2)

The base 12B weights went through each way a fine-tuned model could come back from the Spark, and were checked on the first 20 dev items against the official Ollama tag (details: [spark-plan.md](spark-plan.md), "Export test"; decision 65).

| Path | Forced JSON | Same answers as the official tag (type, year, issues) | Median per document |
| --- | --- | --- | --- |
| Official tag `gemma4:12b-it-q4_K_M` | works | – | 4.2 s |
| llama.cpp GGUF, `Q4_K_M`, into Ollama | works | 20/20 | 4.6 s (4.2 s with the official tag's draft model) |
| Safetensors into Ollama at int4 | refused | not comparable (no forced JSON); without it, 20/20 type, 14/14 year | 5.9 s per page, without the page check |
| 4-bit MLX | the app can't call it | without forced JSON, 20/20 type, 13/14 year | 3.0 s per page, without the page check |

**Quality flag on the int4 import.** Asked a text-only question ("Say hello in three words", thinking off, temperature 0), it answered with a loop: "Hello, how are? (Wait, that's not right.) **Hello, how are?** (Still not quite right.)…" until the token limit. Asked again later, word for word the same. The official tag ("Hello, how are you?") and the GGUF import ("Hello, my friend.") answer normally. It read the 20 test images correctly, so the damage may show only off the beaten path, but it's a sign that something in that path (int4 quantization or Ollama's MLX runner) hurts the model. One more reason not to use it.

## How the OCR got here (development set)

Photo false rejections on the dev set, as each fix went in (decision 42):

| Step | Photo false rejections |
| --- | --- |
| First full dev run (page flattening by brightness, first-guess thresholds) | 41/86 |
| Thresholds set from the measured data, read-best orientation, page-shape check | 19/86 |
| Page found by its edges (shadows no longer split it), tilt straightened, lighting evened out before OCR | 1/86 |

Text PDFs and scans had no errors from the start.

## Known limitations

1. **Synthetic only.** The real held-out set (10–20 of Tabeen's photos, counts only) is the honest check. Real phone photos have glare, curled paper, fingers and busy backgrounds that the generator doesn't make. The print pack's first batch shows the synthetic photos are much easier than real ones (above).
2. **Same author for generator and rules.** The rules were designed from CRA's public sample and one reassessment; the generator copies the same layout. A real NOA layout change would hit both.
3. **One reassessment sample.** Reassessment layout and wording come from a single public example.
4. **Non-document photos** are artificial (see above).
5. **Thresholds** (sharpness, brightness, confidence) were tuned on synthetic degradations; real cameras may need different values.

## Reproduce

```bash
uv run python -m lintel.generator --out data/test --seed 7331
uv run python -m lintel.evaluation run --manifest data/test/manifest.jsonl --backend rules \
  --workers 4 --out eval_results/test-rules.jsonl --report-out eval_results/test-rules.md

# each vision model, one request at a time (Ollama 0.34.1 or later; runbook section 1)
uv run python -m lintel.evaluation run --manifest data/test/manifest.jsonl \
  --backend vlm:gemma4:12b-it-q4_K_M --out eval_results/test-vlm-gemma4_12b-it-q4_K_M.jsonl \
  --report-out eval_results/test-vlm-gemma4_12b-it-q4_K_M.md
```

Full reports, with every breakdown, are in `eval_results/` (local, gitignored).
