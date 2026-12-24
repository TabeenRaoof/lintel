# Progress notes

One short entry per session: what was done, what was decided, what's next.

## 2026-10-30 / 31: scoping and T1–T2

**Done**
- Worked through the Build Plan's first steps: goal and guardrails confirmed, first open questions answered (decisions 1–28).
- Verified with PyMuPDF on CRA's public sample that the tax year can be read from word positions (finding 14).
- Task list approved ([tasks.md](tasks.md)).
- T1: repo skeleton (uv, Python 3.12, pytest, ruff, README, `.env.example`).
- T2: verification contract (`contract.py`), year rule with early-year window (`year_rule.py`), judgment step and single entry point (`decide.py`). 26 tests pass.

**Decided:** portal name Lintel; Ollama native on the Mac; React front end; easy negatives from RVL-CDIP plus local; completeness rule; per-issue warnings.

**Next**
- ~~Tabeen reviews T2~~ Approved.
- T3: evaluation script.
- Nov 2: DGX intro, ask the organizer questions.

## 2026-10-31 overnight: plan

Tabeen asked for everything that doesn't need him to be built overnight (decision 32). Order, each step committed on its own so it can be reviewed or reverted separately:

1. **T3** evaluation script.
2. **T4 + T5** text-layer rules and the synthetic NOA / reassessment generator (they're tested against each other and against CRA's sample).
3. **T6 + T7** negatives (generated locally) and scan / photo versions; generate the dataset into gitignored `data/`.
4. Evaluate the text-layer rules; write the numbers to `docs/results.md`.
5. **T8** OCR rules backend (installs Tesseract with Homebrew); evaluate.
6. **T9** model shortlist (research only); **T10** vision-model backend, tested against a fake Ollama server; runbooks for the Mac benchmark and Spark session 1 (**T11**).
7. **App:** T13 skeleton (FastAPI, Postgres, Alembic, Docker Compose, seed data), T14 applicant flow, T16 caseworker flow with the agency-isolation test, React front end.

**Left for Tabeen (needs a decision, his machine time, or his documents):** approving the model shortlist and downloading models beyond the 7B baseline, Spark sessions, the real held-out evaluation, the RVL-CDIP license call, his ~20 everyday photos, the GitHub repo.

## 2026-10-31 overnight: what got done

**Done** (every step committed separately; 106+ tests pass; lint clean)
- **T3** evaluation script: resumable, parallel, per-row runtime details, exact 95% upper bounds, aggregate-only mode for the real set, and a `compare` command.
- **T4–T7** text-layer rules and synthetic generator: NOAs and reassessments, hard and easy negatives, scans and phone photos, all stamped. Dev set (seed 2026) and held-out test set (seed 7331).
- **T8** OCR backend: page flattening, read-best orientation, tilt and lighting correction, readability thresholds tuned on dev only.
- **T9** model shortlist drafted; **T10** vision backend, with `qwen2.5vl:7b` run on the full test set.
- **T13–T16** the portal: FastAPI, Postgres, Alembic, Compose, Dockerfile; applicant and caseworker flows; agency-isolation test; audit log; background worker (off by default). React front end (built by a sub-agent, reviewed, checked end to end in a headless browser).
- Docs: [results.md](results.md), [runbooks.md](runbooks.md), [model-shortlist.md](model-shortlist.md), [presentation-outline.md](presentation-outline.md), decisions 29–47.

**Results** (synthetic test set; see [results.md](results.md))
- Rules pipeline: 1/283 false rejections (≤ 1.7%), 0/317 misses (≤ 0.9%), year right on 350/350 readable NOAs, p95 1.7 s (text PDFs 10 ms).
- qwen2.5vl:7b: the same outcomes, 4–5 times slower, and certain (confidence 1.0) but wrong on every housing-office letter asking for an NOA. It doesn't beat the rules on synthetic data.

**Decided:** application date set at creation, Pacific time, caseworker-only changes (29); early-year window not demoed (31).

**Next (for Tabeen)**
1. Review the Proposed decisions (rows 30, 33–47), especially the warning wording (`src/lintel/app/messages.py`) and the completeness refinement (33).
2. Approve or change the model shortlist; then the Mac benchmark (runbook section 1).
3. Nov 2 DGX intro: ask the organizer questions; book Spark slot 1 for Nov 5–6.
4. Take ~20 everyday photos (nothing personal) for the easy negatives; decide on RVL-CDIP.
5. Run the real held-out set yourself (runbook section 4).
6. Create the private GitHub repo and push.

## 2026-10-31 afternoon: approvals and the model comparison

**Done**
- Tabeen approved every Proposed decision (30, 33–47) and the model shortlist (48).
- Vision checker: thinking turned off in every request (50). Exact tags pinned: Ollama's plain `qwen3-vl` tags are the Thinking versions (49).
- Found that Ollama 0.33.0 gave Gemma 4 only ~268 image tokens per page (Qwen3-VL gets 1,242). Upgraded Ollama to 0.40.13 with Tabeen's OK, which gives Gemma 569 (52). All three small models rerun on the new version.
- Evaluation report: a "Document type" section (was the document named correctly, by kind), for rule 3 of decision 51.
- Demo pack: `python -m lintel.generator.demo` writes eight named, stamped files matching the demo date, each checked in advance.
- Front-end tests (Vitest, 20), a GitHub Actions workflow, a system diagram in the README, a `photos-manifest` command for the everyday photos.

**Decided:** shortlist approved; how the better model is picked, agreed before running (51); Ollama upgrade (52); on a tie, Gemma is chosen over Qwen (53).

## 2026-10-31 evening: comparison results

**Done**
- The three small models ran on all 600 test items, one at a time, on Ollama 0.40.13 (15:53–18:50). Latency stayed steady throughout.
- Decision 51 applied: `gemma4:12b-it-q4_K_M` is the small model (54). Ties on false rejections and misses; rule 3 decided it (housing-office letters 10/10 against 0/10 for both Qwen models). Also the fastest: 6.4 s p95.
- No small model beats the rules on false rejections, so the app's fast check stays the rules pipeline (43).
- Write-up in [results.md](results.md); presentation outline, shortlist and tasks updated. The 7B's report regenerated with the "Document type" section.
- Full test suites pass (112 Python, 20 front-end). Ollama server stopped.
- Runbook section 4: commands to run the vision models on the real set (aggregate-only, Mac only).

**Decided:** on a tie, Gemma over Qwen (53); the small model (54).

**Open**
- A vision model alone can make an upload pass when plain code finds no NOA page (55): the cause of Qwen3-VL's two misses. Fix proposed, not built.
- Print pack built (56): 16 synthetic documents, 36 pages, in `data/print/`, for Tabeen to print and photograph (runbook section 7). Every clean PDF gets its expected result. Waiting for the photos.
- Layout differences between real and synthetic NOAs: Tabeen to describe in words, if he sees any.

## 2026-11-02: print pack, batch 1

**Done**
- Tabeen printed the print pack and photographed all 36 pages (iPhone 16, varied conditions; no location data, nothing personal in frame). Photos sorted into `data/print/photos/` by page order, confirmed by the labels and page numbers the OCR found.
- Rules: 7 of 11 real NOAs wrongly warned (synthetic photos: 1 of 78). Gemma: 3 of 11, all from the page check. All 5 wrong documents warned by both. Write-up in [results.md](results.md).
- Experiment: OCR at full resolution gave 6 of 11, so it isn't only resolution.

**Decided:** nothing new.

**Open**
- Fixing photo reading and the page check on real photos, with batch 1 as the development set (57, proposed).
- Decision 55: real data now favours option C.
- Batch 2 (new pack, after the fixes) for the honest test.

## 2026-11-02 (later): Spark plan v2

**Done**
- Explained why the Spark was barely used: the Build Plan gave it only the large-model evaluation, and for single requests it is no faster than the Mac (273 GB/s against 400 GB/s).
- Tabeen decided Spark plan v2 (decision 58, [spark-plan.md](spark-plan.md)): LoRA fine-tuning of Gemma 4 31B and 12B, train big and deploy small, and one concurrency benchmark.
- First step 1, the feasibility check (in [spark-plan.md](spark-plan.md)). Unsloth lists both sizes, but nothing confirms 12B vision training. 31B QLoRA needs about 22 GB, so the "laptop can't hold it" claim holds only for 16-bit (about 62 GB). Exporting a fine-tuned Gemma 4 with vision to Ollama is unverified and the riskiest step. The MIDV-2020 license isn't confirmed.
- First step 2: dataset v2 draft (decision 59, [dataset-v2-spec.md](dataset-v2-spec.md)), with seven questions.
- First step 3: organizer questions listed in [spark-plan.md](spark-plan.md).

**Open**
- Tabeen: answers to the dataset questions; organizer answers; Spark bookings for S1–S4.
- ~~The demo app~~ Answered (decision 60): keep the existing stack. Checked Nov 2: 120 Python and 20 front-end tests pass, and the app runs on SQLite without Docker (applicant upload, warning, caseworker queue, agency isolation, override needs a note).
- Tabeen's answers on Spark plan v2 recorded (decision 60). Started: the E4B download for its zero-shot baseline, then the 12B export test. The network gives about 0.6 MB/s, so E4B (6.6 GB) takes about 3 hours and the 12B weights (25 GB) about 12; the 12B download is paused until E4B is in.
- Decisions 55 and 57, and the photo-reading fix, still waiting.


## 2026-11-02 (evening): batch upload, HEIC, dataset answers

**Done**
- **Batch upload** (decision 62), built as the demo feature: one adult chooses all their files; each page is labelled (`src/lintel/verification/pages.py`: the rules by default, a model through `BATCH_BACKEND`, with the dataset v2 answer shape); pages are grouped into documents in plain code (`grouping.py`); a slot is proposed for each (`app/batch.py`); the applicant confirms or corrects in a table sorted by slot, with page thumbnails; each confirmed document goes through the existing upload and check. New table `upload_batch` with an Alembic migration (applies and rolls back cleanly).
- On the synthetic demo pack, the rules sorted all 14 pages into the 8 right documents in 2.6 s, with the expected slots (A, B, wrong year, not needed, unreadable).
- **iPhone photos (HEIC)** accepted and converted to upright JPEG without metadata (decision 63). Tests: an iPhone-style HEIC (sideways pixels, rotation tag, location) uploads, is checked as a 2024 NOA, and is stored upright with no location; the slot card accepts `.HEIC` files even when the browser gives no type.
- Tests: 153 Python (33 new), 24 front-end (4 new); lint and type checks clean; production build works.
- Dataset answers recorded (decision 61); the old test set is frozen as v1. Spark session 1 logistics recorded (decision 64).
- Started: Gemma 4 E4B zero-shot on the v1 test set (600 items), the fallback's baseline.

**For Tabeen to review (Walkthrough)**
- `grouping.py` (the five rules in its docstring), `batch.propose_slot()` and `batch.confirm_batch()`.
- Claude's choices in decision 62 (unreadable pages alone, PDFs never joined, slot-only corrections, unused files kept).

**Later the same evening (home network, about 46 MB/s)**
- **E4B zero-shot on v1** ([results.md](results.md)): 1 false rejection (the shared one), 4 misses (housing-office letters called 2025 NOAs, the decision-55 gap), year right on all 350 readable NOAs, 2.5 s / 3.5 s. Loses to the 12B on misses by decision 51.
- **Export test** (decision 65, Proposed; [spark-plan.md](spark-plan.md)): base 12B weights into Ollama at int4 work with images (20/20 type, 14/14 year) but refuse forced JSON and are slower (5.9 s); 4-bit MLX works (20/20, 13/14, 3.0 s) but the app can't call it. The GGUF route is untested.
- Ollama stopped. The 12B weights (24 GB) and the MLX copy (6.4 GB) are in the session scratchpad; the imported Ollama model `lintel-export-test:12b-int4` (8.1 GB) is still installed.

**Open**
- ~~Decision 65: how the fine-tuned model comes back (Claude proposes merged 16-bit safetensors) and the JSON fallback for runners without forced JSON.~~ Decided the same night: GGUF (below).
- ~~Not checked in a real browser yet (component tests and API tests only).~~ First pass done the same night (below).

## 2026-11-02 (night): GGUF export, batch retention, photo demo pack

**Done**
- **GGUF export test** (decision 65, now Decided by Tabeen's rule): llama.cpp converted the base 12B (language model 99 s, vision file 3 s, `Q4_K_M` 80 s) and Ollama imported it in 10 s. Forced JSON works with images. Item by item it gave the official tag's answer (type, year, issues) on all 20, at 4.6 s against 4.2 s, or 4.2 s with the official tag's draft model. So the fine-tuned model comes back as a GGUF with no app change. The converter needs `transformers` 5.x (its pin, 4.57.6, can't read Gemma 4's tokenizer settings). Fairness rule recorded in decision 65 and [spark-plan.md](spark-plan.md).
- **Quality flag** in [results.md](results.md): the int4 import loops on a text-only question; the official tag and the GGUF import don't.
- **Batch upload changes** (decision 66): at confirmation the batch's files are deleted (audit rows keep type, year and page count only); unconfirmed batches are deleted after 7 days (at startup, hourly, and when opened); JPEG and PNG uploads lose their metadata.
- **The first version of metadata stripping made the checks worse,** and it was caught by the photo demo pack: saving JPEGs again (quality 92) changed what the OCR read on 3 of the 11 photographed NOAs (rules 7 → 8 wrongly warned, Gemma 3 → 6). JPEG metadata is now cut out without touching the pixels (only the rotation tag stays); the stored copies give exactly the originals' results on all 16 documents.
- **Photo demo pack** (decision 67, `data/demo-photos`): from the print pack's photos. Each document on its own: the rules wrongly warned 7 of 11 NOAs, Gemma 3 (as in results.md); Gemma let 1 of 5 wrong documents through, the page-1-only notice (P13), whose year it read right this time while the page check couldn't tell pages were missing (the decision-55 gap). Live batch of 10 photos: Gemma sorted 5 of 6 documents right, the rules 4; both split P02. Gemma took 58 s to sort the 10 photos, the rules 8 s.
- **First browser pass** (Chrome, Claude, scratch database, Gemma for sorting and checking): uploaded P01, P14 and P16 at once; sorting took about 25 s; the table showed upright thumbnails, P01 proposed for slot A, the rest "Don't use"; confirming put P01 in slot A with the missing-pages warning (the known page-check false rejection) and the slot card updated. On disk: the batch folder was gone, the slot held its two files with only the rotation tag, and the audit rows had no file names.
- **Found in the browser pass:** the T4 and the GST/HST notice, uploaded one after the other, were joined into one "Another tax-agency document (2 pages)", because grouping rule 5 joins consecutive non-NOA pages of the same type. Harmless here (both "Don't use"), but wrong. Not changed: it's core logic, for the Walkthrough.
- Tests: 164 Python (11 new); lint clean.

**Open**
- ~~Tabeen: batch 1 is in the training split (decision 60) but now also the demo pack (decision 67); Claude's choices in 66; whether to keep `lintel-export-test:12b-int4` now that 65 is decided; the grouping finding above;~~ Answered (below). The full manual run in a browser before Nov 12 (Claude's pass used 3 documents; the Chrome tool uploads at most 10 MB at a time).
- Gemma sorting a 10-photo batch takes about a minute (one page at a time). Sending pages in parallel would shorten it; not built.

## 2026-11-03 (just after midnight): Tabeen's answers; one PDF per slot

**Decided (Tabeen)**
- The fine-tuned model is tested on a **new set of photos**; batch 1 stays in training and in the photo demo pack (decision 67).
- Claude's choices in decision 66 approved. `lintel-export-test:12b-int4` removed, and the 59 GB of export-test files cleared (scripts and logs kept); the two GGUF test models stay in Ollama.
- Grouping rule 5, one PDF per slot made on request, downloads for applicant and caseworker (decision 68).

**Done**
- **Grouping:** non-NOA pages join only when the same kind and "Page N" carries on. Tests include the browser case (T4, then GST/HST notice: two documents now).
- **One PDF per slot** (`src/lintel/app/pdfs.py`): applicant "Download as one PDF" on each slot card; caseworker "Open all pages as one PDF" on each slot. Checked with P05's three real photos through the running app: three upright Letter-shaped pages, and the PDF is the size of the photos (they go in byte for byte). An NOA and its reassessment come out in one PDF, NOA first, each still with its own check.
- Tests: 168 Python (4 new), 25 front-end (1 new); type check and build clean.

**For Tabeen to review**
- Claude's choices in decision 68 (page size, file name, notice page for a damaged file, downloads not audited).
- Walkthrough list: `grouping.py` (rule 5 changed), `batch.propose_slot()`, `batch.confirm_batch()`, and now `pdfs.slot_notices()`.

## 2026-11-03: Spark session 1 kit

**Decided**
- When the Spark is needed: S1 Nov 4 (booked, 90 minutes), S2 Nov 6–7 (12B), S3 Nov 7–8 (31B), S4 Nov 9 (buffer); evaluation Nov 9–10, write-up Nov 10–11. S1 gates the dataset sizes and success bars.
- S1 in 90 minutes (decision 69): only the 12B smoke test and the 31B 16-bit memory and speed test; export and concurrency move to S2.

**Done**
- `spark/s1/`: RUNBOOK.md (minute by minute, with fallbacks), `check.sh`, `download.sh` (parallel, resumable, plain curl), `ready.sh`, `install.sh` (inside NVIDIA's PyTorch container, keeping its PyTorch), `train_smoke.py` (writes `result.json` as it goes, so a crash leaves a record), `make_kit.py` (the USB folder: scripts plus 50 synthetic dev pages with generator labels, 5.7 MB).
- Checked: both model repos are open (Apache 2.0, no token); `transformers` 5.17.0, the newest Unsloth allows, has both Gemma 4 architectures; the download and ready scripts work (tested on a tiny public repo, including a resumed download). Tests: 3 new (171 Python).
- Not testable on the Mac: anything that needs Unsloth and the GPU. Tabeen can paste errors into the chat during the slot.

**Open**
- Tabeen: copy `data/spark-s1/lintel-s1/` to a USB stick; the organizer questions in the runbook.


## 2026-11-03 (11:30 to 12:30): Spark session 1, no training possible

The slot took place on Nov 3, not Nov 4. Tabeen ran the kit; Claude helped over chat.

**Found**
- The machine: NVIDIA GB10, 121 GB of shared memory (115 GB free), 3.4 TB of free disk, Ubuntu 24.04.5, driver 580.178.04, CUDA 13.0, Docker 29.6.2, Python 3.12.3. Hugging Face downloads at about 37 MB/s.
- **Students get the chat and its API only.** The account has no sudo and no Docker access, the organizer won't install anything, and no new models may be downloaded (the 12B download was stopped and its partial files deleted). What's installed is Open WebUI (`localhost:8080` on the Spark) with four Ollama models: `qwen3:32b`, `qwen3:8b`, `gemma3:4b` and `nomic-embed-text:v1.5`. Only `gemma3:4b` reads images. Ollama's own port (11434) doesn't answer; everything goes through Open WebUI.
- So fine-tuning on the Spark is out: no way to run the training, no model in a trainable format (Ollama models are quantized GGUF). Decisions 65 and 69 and the Spark plan's sessions S2 to S4 are on hold (decision 70).
- The organizer said at the first session (Nov 2) that models could be fine-tuned; that was a miscommunication.

**Open (decision 70)**
- Tabeen: what replaces the fine-tuning step, and how the project uses the Spark at all. The Spark plan says the judges score Spark use; ask the organizer how they expect it when students only get the chat and API.
- Organizer: can the API be reached from a laptop, are API keys offered, and is the Spark available during the Nov 12 presentation.

**Later the same day (Tabeen)**
- Using the Spark means using its API; that's the only way.
- No remote access: the API answers only on the Spark itself, so anything that calls it runs there.
- Tabeen created an API key (kept by Tabeen; never in the repo or the chat).
- The organizer brings the Spark to the presentation room on Nov 12, and it can be used there.
- Next slot: Nov 4, 2 hours.

## 2026-11-03 (afternoon): Spark session 2 kit, the API

**Found (Tabeen, on the Spark):** the API key works, and Open WebUI passes Ollama's own API through at `/ollama` (the model list came back). Python can make virtual environments and pip is there. No Tesseract and no Node.

**Done**
- App: an optional `OLLAMA_API_KEY`, sent as a Bearer header only when set (`vlm.ollama_client`), for the upload check, the page sorting and the evaluation. The request settings now live in one place (`vlm.CHAT_SETTINGS`), so the kit sends exactly what the app sends.
- `replay:<answers.jsonl>` evaluation backend (`ReplayVisionVerifier`): answers recorded on the Spark, matched to each page by the SHA-256 of the JPEG sent, scored on the Mac like every other model.
- `spark/s2/`: RUNBOOK.md (2 hours), `load.py` and `ask.py` (standard library only), `score.py` (Mac), `setup_app.sh`, `run_app.sh`, `make_kit.py` (616 pages, the app, its pinned packages, both demo packs: 168 MB).
- Tested on the Mac against its own Ollama: `ask.py` on 40 pages, then `score.py` (every page matched its answer, 0 failed checks); `load.py`; the app started from the kit's folder layout with a key set (the key wasn't written anywhere). 5 new tests (177 Python).
- **Found while testing:** Ollama answers a page it saw recently several times faster (Gemma 4 E4B on the Mac: 0.5 s against 1.8 s one at a time), which would flatter a speed test. `load.py` now picks pages at random each run and runs before `ask.py`.
- Mac baseline, Gemma 4 E4B, 12 pages per level (a small first look): one at a time 1.8 s a page, about 38 pages a minute; four at once also about 37 pages a minute, each page waiting 6.7 s. The Mac doesn't answer more pages a minute when several arrive at once.

**Later the same afternoon (better Wi-Fi)**
- Every pinned package (52) has a Linux ARM build for Python 3.12 (`pip download` for the Spark's platform).
- `gemma3:4b` on the Mac, the same model as on the Spark: clearly weaker than Gemma 4 12B, mostly on look-alikes; 32 of its 39 misses are tax years before 1990 on letters, which the app rejects as malformed (results.md). Speed: about 26 pages a minute whether 1 or 16 requests arrive at once.
- `ask.py` and `load.py` now show progress in a log file as it happens (Python held the lines back until the end).

**For Tabeen**
- Claude's choices in decision 71.
- Upload `data/spark-s2/lintel-s2.zip` to Google Drive for the session.


## 2026-11-03 (evening): Tabeen's decisions, built

Tabeen answered the open list (decisions 55, 57, 59, 62, 63, 67, 68, 69, 70, 71; new 72, 73, 74).

**Done**
- **Decision 72 (year rule, option b):** a year outside 1990–2099 on a page the model calls not a notice is dropped and counted (`model_year_out_of_range`), instead of failing the whole answer; on a notice it still fails. Same rule for the batch page labels. Every model report now counts years out of range and NOAs seen by the model only.
- **Decision 55 (option C):** model says NOA, plain code finds no NOA page: the upload passes with a caseworker-only flag, `model_only_noa`.
- **Decision 68:** every caseworker download (slot PDF or single file) writes one `caseworker_download` audit row, after the agency check.
- **Decision 62:** checked that 66's privacy changes are in the code and tested: "Don't use" files deleted at confirmation, unconfirmed batches deleted after 7 days, JPEG and PNG metadata removed.
- **Decision 67:** the photo demo batch already meets Tabeen's condition: P01 (rules split it, the model sorted it right) and P15 (the housing-office letter).
- **Decision 71, amendments:** `load.py` runs every level twice and reports ranges, with a new results file per run and a `--note`; `second.py` (optional, at most 50 minutes) asks `qwen3:32b`, thinking off, about the text of the pages `gemma3:4b` called a notice; the kit carries page 1's text as the rules read it on the Mac (Tesseract version recorded). Each model's report now records the Tesseract version too. Runbook updated.
- Tests: year rule (both paths and the batch labels), the caseworker flag, the download audit rows, `load.py` rounds and ranges, `second.py` against a fake server.
- **Re-scored** (results.md): `gemma3:4b` misses 39 → 7 of 317, failed checks 32 → 0; false rejections and year errors unchanged. All 7 remaining misses now carry the caseworker flag. No other stored result had a year out of range, so their numbers stand. The old reports are kept in `eval_results/before-decision-72/`.
- **Mac throughput baseline** (gemma3:4b, two rounds per level): Ollama's default (1 at a time) gives 18–25 pages a minute at every level; 4 at a time with a 4,096-token context gives the Mac's best, 28–30 pages a minute, with each of 16 people waiting about 35 s. 16 at a time adds nothing, and with Ollama's own context choice (32k per request) it slowed to 8–19 pages a minute on 32 GB. Ollama is back on its defaults.
- **Found:** `gemma3:4b` called 21 look-alikes NOAs (14 were warned for another reason); `second.py` asks about all 21 and the real notices it passed.
  *Correction (Nov 11): the 21 is the Mac's recording (Nov 3). `second.py` asks about the pages the Spark's own answers call a notice, and the Spark's Nov 4 answers called 20 look-alikes a notice: the same pages except `t1-0424`. All 20 were asked in session 3.*
- **Secrets and data check** (decision 74), files and all 43 commits: no data or results folders, no `.env`, no images or PDFs, no key-like strings; `.env.example` holds placeholders only; no GitHub remote yet.
- Kit rebuilt: `data/spark-s2/lintel-s2.zip` (153 MB, 616 pages and their texts, `second.py`). 184 Python tests and 25 front-end tests pass.

**For Tabeen (Nov 4 session)**
- Upload the new `data/spark-s2/lintel-s2.zip` to Google Drive (it replaces yesterday's).
- Batch 2 print pack (Tabeen chose 20 documents, Nov 4): built in `data/print-2/` (45 pages; every clean PDF gets its expected result). Print and photograph it (runbook section 7, "Batch 2"); Claude doesn't open the photos before scoring.

## 2026-11-04 (night): Tabeen's review before session 2

**Done**
- **Second opinion's text:** the word "specimen" is taken out in code (`make_kit.without_specimen`: the stamp, "Specimen notice", "Specimen slip", "(Specimen)" and OCR's broken forms; 414 of 616 page texts had it, none has it now). The extra prompt line is gone.
- **Second opinion = caseworker flag only:** `second_opinion_doubt` and `decide.add_second_opinion`; `score.py --second` applies it on the Mac and prints how many applicant warnings changed (must be 0). Tests.
- **Context in every request:** `num_ctx` 4,096 in `vlm.CHAT_SETTINGS`, used by the upload check, the batch page sorter and the whole Spark kit. Mac check: same speed as the server-side setting (about 29–30 pages a minute at 4 or more at once); same type on 40/40 pages, same year on 24/24 notices.
- **Organizer question 5:** how many requests the Spark's Ollama works on at once, recorded with `load.py --note` or in `results/notes.txt`. `load.py` also keeps what the server reports about the loaded model (`/api/ps`).
- **Round 1 against round 2:** `load.py` prints and saves sustained throughput per round (`by_round`); the Mac's are in results.md (−1% to −28%).
- **Spark slide:** two drafts, "it scales" and "it doesn't scale", with a proposed rule for which one applies ([spark-slide.md](spark-slide.md)).
- Kit rebuilt and zipped again. 191 Python tests pass.


## 2026-11-04 (morning): Spark session 2

**Done**
- **A1, speed:** gemma3:4b on the Spark answers about 49 pages a minute at every level from 1 to 16 at once (1.22 s a page alone, about 19.5 s wait at 16 at once); round 2 −1%. About twice the Mac per page, but it doesn't grow with more at once. Same model file and Ollama version (0.40.13) as the Mac. In [results.md](results.md), "The Spark, session 2".
- **A2, answers:** 616 pages, no errors, scored on the Mac: the same as the Mac's recording except one more miss (8 of 317 against 7), a look-alike letter both called an NOA, where the Spark read a different year. All 8 misses carry the caseworker flag. Identical answer text on 536 of 616 pages. A3 didn't run.
- **Organizer:** yes to installing in the home folder (Q1); the parallel setting is automatic, "expect 4", which doesn't match the measured one at a time; up to 3 models loaded (Q5). Answers in results.md.
- **B, the app on the Spark:** the app started (`casey.ontario`), but Tesseract didn't install: `apt-get download` picked Ubuntu Pro's build, which needs admin credentials (401). The setup check printed a misleading "none". So no OCR on the Spark.

- **B, after fixes on the spot:** Tesseract installed by version from the regular archive; a fresh API key (the first one had a capital S). Then the whole app ran on the Spark, model sorting and OCR included. The photo batch: gemma3:4b split P01 and P02 into one-page documents, misread P01 page 1's year as 2004 (as on the Mac) and called the housing-office letter a 2025 NOA. The check caught the letter ("doesn't look like an NOA").
- **Found a bug in confirming a batch:** documents sent to the same slot are uploaded one after another and the newest stays current, so the letter replaced P02 in Slot B and P02's pages 2 and 3, each checked alone, warned "not an NOA". In results.md.
- The app now logs why a batch sort failed (the server's log only, never the applicant's screen); in the kit zip too.

**Next**
- Tabeen decides the fix for several documents in one slot (join them, stop at the confirm screen, or keep the best one current); Claude recommends joining same-slot, same-type, same-year documents into one.
- **Spark session 3 booked: Monday Nov 9, 2 hours.** Proposed plan, for Tabeen to approve or change:
  1. Before it: build the Slot B fix (once decided), update the kit zip, Tabeen uploads it.
  2. Unzip over `~/lintel-s2` with `unzip -o` (keeps the installed packages, Tesseract and results). If the folder is still there, that answers Q2 for five days.
  3. Rerun the photo batch with the fix; screenshots for the slide, cropped (no terminal, no private link).
  4. A3, the qwen3:32b second opinion (optional, at most 50 minutes): the only part of session 2 that didn't run.
  5. The remaining organizer questions (Q2, Q3, Q4, Q6, Q7) and the `--parallel` value in Ollama's log.
  6. A timed rehearsal of the Nov 12 demo on the Spark, if Q3 allows it.
  A1 and A2 don't need running again.
- Fix `setup_app.sh` (download the regular archive's build; fail loudly when Tesseract is missing), only if the app should run on the Spark on Nov 12 (Tabeen's call; depends on Q2 and Q3).
- Tabeen approves (or changes) the slide rule; Claude fills in version B and drafts its "why" line from the organizer's answer and the measurement.
- Remaining organizer questions (Q2, Q3, Q4, Q6, Q7) when Tabeen has them.

## 2026-11-07: a document chosen by mistake (demo scenario)

**Done** (decision 75)
- Tabeen asked for a demo scenario: a document the application didn't ask for, picked up from the folder by mistake (e.g. a driver's licence), flagged so the applicant can leave it out. The batch already left such documents out ("Don't use", deleted at confirmation); now it shows it.
- The stand-in is a generated invoice from an invented company (`G01-invoice.pdf`, SPECIMEN-stamped) in the photo demo pack's batch, since the generator never makes IDs. Talk track in the presentation outline, step 6.
- Found first: gemma3:4b gives non-NOA pages the nearest type from its list (an invoice as "another tax-agency document", a business letter as "a letter from a housing office"); both were still left out. The table now says "Not a Notice of Assessment" for any page the model calls not an NOA; the rules keep their own labels.
- The row gets a "Not part of this application" badge, and a line under the table says anything set to "Don't use" is deleted when the applicant finishes.
- Checked in Chrome on the Mac with gemma3:4b sorting the 11-file batch: the invoice row comes out as intended. But page 3 of P02, a real NOA page that the model called not an NOA, got the same badge. The rest matches Nov 4: P02 split into three, P15 (the letter) proposed for Slot B, P01 page 1 read as 2004. The photo demo pack's README (rules, Gemma 4 12B) has G01 right with both; its P13 flipped back between runs (results.md).

**Next**
- Tabeen reviews the wording (the note and the line under the table) in the browser.
- The kit zip has it for Nov 9; on the Spark, the batch is 11 files.
- Still open: the fix for several documents in one slot (Slot B), which the same batch demo depends on. The badge on P02's page 3 comes from the same sorting errors (photo-reading fixes, later).

## 2026-11-08: batch sorting fixed on photos; duplicates

**Done** (decisions 76 and 77; numbers in results.md)
- Why documents were sorted wrongly: on print batch 1, gemma3:4b called 17 of 20 later NOA pages "page 1", so grouping split every notice; it also took the letter and the GST/HST look-alike for NOAs and misread two years. The rules (OCR) were never wrong about "Page N", years or look-alike names, but missed many.
- Fixed: the model reads "Page N" (36 of 36 right); a new `rules+vlm:<model>` page classifier merges both readers page by page; grouping joins the "More information" page and keeps numbered pages together despite a misread year; the document's year is decided by a vote. Batch 1: 16 of 16 documents sorted right with rules + gemma3:4b (from 3 with gemma3:4b alone). Development-set numbers: batch 2 is the honest test.
- Duplicates: a file whose pages are exactly another file's pages is tagged "Duplicate", set to "Don't use", and not sent to the model. In the demo pack as D01 (P02's page 2 under a neutral name).
- The photo demo pack's README now sorts through the app's own code and compares the rules, gemma3:4b, and both; the Spark's `run_app.sh` uses `rules+vlm:gemma3:4b`. Kit zip updated.
- Checked in Chrome: all 8 documents of the 12-file batch sorted right.

**Found, not fixed**
- After confirming, the upload check (the rules) warns "Some pages seem to be missing" on P01 and P02, both whole: the photo-reading weakness of the single-document check (rules wrongly warn 7 of 11 NOAs on photos; decision 57). With gemma3:4b as the check it's no better on these two. Tabeen decides whether to fix it before Nov 12.

**Next**
- Tabeen: the core-logic walkthrough now includes `merge_page`, the grouping changes and `find_repeats`.
- Freeze the code (record the commit) before batch 2 is scored.
- Spark session 3 (Nov 9): unzip the kit over `~/lintel-s2`, rerun the batch (12 files) with the new sorter.
- Still open: several documents sent to one slot (Slot B); less likely to show now that the notices stay whole.

## 2026-11-09: optional slots, drag and drop

**Done** (decisions 78 and 79)
- Each adult who needs NOAs now also gets two optional slots: Proof of Income Statement (P) and ID or status document (I). Uploads there are kept as they are, never checked; the caseworker sees "Not checked". Progress and the caseworker queue count A and B only.
- The batch proposes slot P for a Proof of Income Statement (the rules read its title; not inside a letter). Nothing recognises an ID: a document we can't tell is tagged "Not recognised", with a note pointing to slot I. Documents put in one optional slot go in as one upload.
- Demo: G02, a generated Proof of Income Statement (SPECIMEN-stamped PDF), in the photo demo pack's batch (13 files now). The invoice G01 is now tagged "Not recognised"; the talk track (presentation outline, step 6) changed with it.
- The batch upload takes files dragged onto its box.

**Next**
- Tabeen reviews: who gets the optional slots (adults who need NOAs only), one slot each, and the new wording.
- Applications created before today have no P or I slots: start a new one for the demo.

## 2026-11-10: Spark session 3, the last

**Done**
- **Kit:** `~/lintel-s2` survived from Nov 4 to Nov 10. The first unzip used Nov 4's zip, still in `~/Downloads` (10 batch files). The Nov 9 zip (`ad09507`, 13 batch files) was then downloaded, the old one renamed `lintel-s2-nov4.zip`, the batch folder cleared and the kit unzipped again (`unzip -o` never deletes a file). The Spark's Tesseract is 5.3.4.
- **Batch demo:** the 13 files sorted as on the Mac on Nov 9, on all 9 rows. About 28 s to sort on the Spark against 15 s on the Mac, one run each: no speed claim. In [results.md](results.md), "The Spark, session 3".
- **Caseworker:** the optional slots behave as designed; three oddities, explained on Nov 11 (results.md).
- **A3, the second opinion:** qwen3:32b flagged all 20 look-alikes gemma3:4b had called a notice, and 10 of 367 real notices, all 10 photos with thin OCR text. About 26 minutes.
- **Organizer:** 3 minutes in all per person or team, as a video or a talk; no live Spark demo on Nov 12; Q4 still open (results.md).
- **Demo recording:** a 49 s clip (H.264, 30 fps, 1858×962) with the private link blurred and the browser bar cropped. The sort plays 8× faster, labelled with its real time ("about 28 s"). No narration yet. Checked with OCR every 0.1 s: no readable private link. On the Mac it is `~/Downloads/Lintel demo on Spark 2026-11-10.mp4` (the session's notes call it "(edited)"). The other versions show the private link. No video goes in the repo.
- Screenshots for the slides (Firefox print to PDF, stitched across page breaks, cropped to the content): `docs/screens/spark-2026-11-10/`.

**Found**
- **The caseworker sign-in failed** for `casey.ontario` (the error text wasn't recorded). Fixed by stopping the app, deleting `~/lintel-s2/app/data` and starting it again (new password). That also deleted the first application, so the demo was redone. Cause unconfirmed: Nov 4's password still set (the seed never changes a password), a typo, or the cookie: the applicant tab was on `127.0.0.1:8765` and the runbook's link uses `localhost:8765`.
- **A Mac run that morning (09:49) showed old wording** and blank "Use for" cells on P01, P02 and G02, on a clean `ad09507` checkout (two screenshots, the top and the tagged rows, kept on the Mac like every image; evidence only, not a result). Explained on Nov 11.

## 2026-11-11: session 3 recorded; the oddities explained

**Done**
- Session 3's results unpacked to `eval_results/spark-s3/results/`, next to session 2's. Nov 4's five files match `eval_results/spark-s2/` by SHA-256 (`setup-app.txt` matches the rerun's copy).
- **A3 recounted** on the Mac from the generator's labels: every number matches the Spark's log (results.md).
- **"21 look-alikes" traced:** the Mac's recording (Nov 3). The Spark's Nov 4 answers called 20 look-alikes a notice, and those 20 are what A3 asked about. Corrected in the Nov 3 entry and in results.md.
- **The Mac run of Nov 10 ran old code.** It wrote application 3 and batch 3 to the repo's own `data/lintel-dev.db`, so the server ran from this folder, not from a kit copy. Application 3 has slots A and B only, while `ad09507` gives every adult A, B, P and I. The batch used `rules+vlm:gemma3:4b`, which first appears in `7d76cd3`. So a server started with code between `7d76cd3` (Nov 8, 00:57) and `ad09507` (Nov 9, 01:25) was still running. Most likely it was the one started on the evening of Nov 8, since the first application in that database is from 23:16 (unconfirmed).
  - The server reads the front-end files from disk on every request, so it served the new front end (rebuilt Nov 9 at 01:24) with the old API.
  - The old API's slot list has no `label` or `required`, so the new front end's option text came out empty: the blank "Use for" cells.
  - The old API also explains the old note and badge, and G02 read as a 2025 NOA (no Proof of Income Statement rule yet).
  - Why `pgrep` found no server at 09:57 is unconfirmed.
  - The two unzipped kits under `data/spark-s2/` (`lintel-s2`, and `lintel-s2 2`, unzipped Nov 10 at 09:49) are both the Nov 9 build and hold no database, so they are not the cause.
- **Oddities a to c** (results.md, "The caseworker side"): "NOA pages: 2" lists which pages, not how many; the check after a batch is the rules alone, and their OCR misses photo pages; the audit keeps the sorter's labels, and 1999 is the invoice's own date. No code changed.
- Runbook lessons in [runbooks.md](runbooks.md) (section 8); to-dos in [tasks.md](tasks.md); decision 75 now points to 78 for the changed note and badge.
- A 3-minute version of the talk, proposed in [presentation-3min.md](presentation-3min.md); [presentation-outline.md](presentation-outline.md) unchanged until Tabeen approves.

**Next**
- Tabeen: the 3-minute talk (order, wording, whether to name the company), narration for the clip, in person or a submitted file, organizer Q4.
- Tabeen decides whether to fix oddities a to c, and the "pages missing" warning on photos, before Nov 12.
- Still open from before: the review of decisions 78 and 79, the core-logic walkthrough, freezing the code before batch 2 is scored.

**Later on Nov 11: the deck** (decision 80)
- Tabeen approved the 3-minute talk: the demo third, his parts 3 and 4 merged, the company not named. [presentation-3min.md](presentation-3min.md) is now the script; the outline points to it.
- Built `data/presentation/Lintel-3min.pptx` (gitignored, since it holds the clip): five slides in the app's green, the 49 s clip embedded on slide 3 with a cover frame from it, and the script with timings in the speaker notes. Passes the file checks; every slide rendered and checked in LibreOffice. Not opened in PowerPoint or Keynote, since neither is on this Mac.
- LibreOffice installed with Homebrew for that check (a stale cask record from Oct 1 had to be cleared first).

## 2026-12-24: the repository goes public

**Done**
- Tabeen made `TabeenRaoof/lintel` public (decision 81). GitHub had `main` up to Nov 4 (`8dfd2e1`); the 11 commits since and today's were pushed after the secrets and data check of the files and the whole history.
- Vite 8.3.5 → 8.3.8 (its dev server's remote code execution advisory, fixed in 8.3.7) and parse5 8.0.1 → 8.1.1 (a denial-of-service advisory, through jsdom in the tests). `npm audit` finds nothing; a clean `npm ci`, the front-end tests and the build pass.
- For readers of the public repo: the Feature Spec's "How to use this skeleton" section and unanswered prompts removed (it said to delete them before sharing); a status line on the Feature Spec and the Build Plan pointing to decisions.md; links to screenshots, which are never committed, now plain text; a test application's name taken out of results.md. README: CI badge, test counts, the `--build` note, `npm ci`, Tesseract on Ubuntu.
- 208 Python tests and 29 front-end tests pass; ruff clean. CI on GitHub passed (207 passed, 1 skipped: the CRA sample isn't there); `astral-sh/setup-uv` v6 → v7 after its warning that v6 runs on the deprecated Node 20.

**Next**
- Tabeen: a licence, or none.

