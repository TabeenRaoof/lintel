# Task list — Lintel NOA verification (to Nov 12)

Proposed and approved 2026-10-31 ("for now"; changes discussed as they come up).

## Status (updated 2026-11-03 evening)

| Task | Status |
| --- | --- |
| T1–T3 | Done |
| T4 text-layer rules, T5 generator | Done |
| T6 negatives | Done with local negatives; Tabeen's ~20 photos pending (`photos-manifest` command and runbook section 6 ready); RVL-CDIP not used (decision 45) |
| T7 scans and photos | Done (one form per document, decision 41) |
| T8 OCR rules | Done; test-set results in [results.md](results.md) |
| T9 model shortlist | Approved Oct 31 ([model-shortlist.md](model-shortlist.md), decision 48) |
| T10 vision backend | Done; small-tier comparison done: `gemma4:12b-it-q4_K_M` picked (decision 54, [results.md](results.md)); the combine step settled Nov 3: a model-only NOA passes with a caseworker flag (decision 55, option C); a year out of range off a notice is ignored (decision 72) |
| T11, T12 Spark | **Superseded by Spark plan v2** (decision 58, [spark-plan.md](spark-plan.md)): fine-tuning in sessions S1–S4. **On hold since S1 (Nov 3):** students get the Spark's chat and API only, so no fine-tuning there; the Spark is used through its API, on the Spark itself (decision 70). S2 kit (Nov 4): measure the API (two rounds per level), try the app on the Spark, optional qwen3:32b text second opinion (decision 71 with Tabeen's amendments, `spark/s2/`). **No fine-tuning before Nov 12** (decision 73) |
| T13 app skeleton | Done (FastAPI, Postgres, Alembic, Compose, Dockerfile, React) |
| T14 applicant flow | Done |
| T15 background check | Built, off by default (conditional on T12) |
| T16 caseworker flow | Done, including the full per-adult checklist (originally an after-Nov-12 item). Nov 3: every caseworker download writes an audit row (decision 68) |
| T17 real held-out set | Needs Tabeen (runbook section 4) |
| T18 write-up | Outline drafted ([presentation-outline.md](presentation-outline.md)); demo pack ready (`python -m lintel.generator.demo`, runbook section 5). **Nov 2:** photo demo pack from the printed-and-photographed pages (`python -m lintel.generator.photo_demo`, decision 67), so the demo shows rules against the model on real photos. **Before Nov 12: a manual run of the whole demo in a real browser** (Tabeen; Claude did a first pass in Chrome on Nov 2, see progress.md) |
| Extras | Front-end tests (Vitest, 20 tests); CI workflow for GitHub Actions (runs once the repo is pushed; cut-order item 2, done anyway); print pack for real-camera photos (decision 56, runbook section 7): batch 1 photographed Nov 2 (the development set); **batch 2 approved Nov 3** as the honest test (decision 57): built Nov 4 (`data/print-2/`, 20 documents, 45 pages); Tabeen prints and photographs it, and Claude doesn't open the photos before scoring; evaluation code and rules frozen and the commit recorded before it's scored |
| GitHub push | Done Nov 4 (Tabeen asked): private repo `TabeenRaoof/lintel`, `main` pushed after a secrets and data check of the files and the whole history. Before every push: the same check. Private until Dec 24 (decision 74). **Dec 24:** public (decision 81); `main` pushed again after the same check |

## How to read this

- **Review type.** Claude writes all code (decision 1). *Walkthrough* = core logic; Claude explains it line by line and Tabeen must be able to defend it in an interview. *Skim* = scaffolding; Tabeen checks it does what it says.
- **Hours** are Tabeen's time: reviewing, running, discussing. The Build Plan's 18–25 h assumed Tabeen building alongside; with Claude writing, the estimate is about 14–21 h (including React), against about 12–24 h available. It fits, but the buffer is thin, so the cut order still applies.
- **Must** = part of the Nov 12 deliverable. **If time** = only after every Must is done.

## Changes from the Build Plan

1. Docker Compose moves from repo setup to the app phase. The evaluation and generator run as plain Python on the Mac and don't need containers.
2. CI, the agency settings screen (a seed file instead) and multi-document page notes are out of the Nov 12 scope (cut order items 2, 3 and 5).
3. The live background worker is conditional: it is built only if the evaluation shows the large model beats the small one on hard negatives (Build Plan finding 17).

## Phase 0 — Prep (Oct 31 – Nov 2)

| # | Task | Done when | Review | Hours | Priority |
| --- | --- | --- | --- | --- | --- |
| T1 | **Repo skeleton.** uv project on Python 3.12, folder layout, ruff and pytest set up, README with run commands, `.env.example` with placeholders only. | `uv run pytest` passes one smoke test; README explains how to run it. | Skim | 0.25–0.5 | Must |
| T2 | **Verification contract and year rule.** The result shape from the Build Plan as typed models, the issue codes, the backend interface every checker implements, and `required_years()` with the early-year window (decisions 7 and 10). | Tests pass for: 2026 application before and after June 1; cutoff checked on application date; an agency-specific cutoff; slot A always Y−2. | Walkthrough | 0.75–1 | Must |
| T3 | **Evaluation script.** Reads a manifest (file, true class, true year, input type, set). Runs one backend and writes each result row to disk as it finishes, resuming on restart. Has `--limit` and `--workers` options, and records model and runtime details on every row. Reports false-rejection rate, miss rate, year accuracy and p95 latency, by input type and by set, never pooling synthetic and real; small sets get counts, not percentages. Has an **aggregate-only mode** for the real held-out set that writes counts only (no file names, no extracted values). | Runs end to end on a tiny manifest with a stub backend; killing it mid-run and restarting resumes with no duplicate rows. | Walkthrough | 1–1.5 | Must |

**Nov 2:** DGX intro, 12:00–1:00 PM, Room 207. Ask the organizer questions.

## Phase 1 — Data and rules (Nov 3 – 5)

| # | Task | Done when | Review | Hours | Priority |
| --- | --- | --- | --- | --- | --- |
| T4 | **Text-layer rules backend.** PyMuPDF. Detects a text layer. Document type from titles and phrases (plus T451 as a secondary signal). Tax year from word positions on the "Tax year" row, cross-checked with the body sentence (finding 14). Completeness rule (finding 15). Each page tagged with its year (finding 17). | CRA sample returns NOA, 2024, complete, NOA pages [1, 2]. Tests cover the confusers: date issued, street numbers, the "Tax assessment" heading, a missing page 2, mixed years. | Walkthrough | 1–1.5 | Must |
| T5 | **Synthetic generator: NOA and reassessment text PDFs.** Fake Canadian names and addresses; placeholder header with no official marks; the same SPECIMEN stamp in the same spot on every page of every class; no unstamped mode; 2–4 pages; year confusers (date issued years later, year-like street numbers, RRSP year). | Generates N documents plus a manifest. A test fails if any page lacks the stamp. Looks close to the CRA sample side by side. | Walkthrough on stamp and labels, Skim on layout | 1–1.5 | Must |
| T6 | **Negatives.** Hard: synthetic T4, T1 page, GST/HST and CCB notices (same stamp), wrong-year NOAs, page-1-only NOAs. Easy (decision 24): RVL-CDIP subset if practical, plus generated blank pages, letters and invoices, plus ~20 everyday photos from Tabeen. | Manifest counts reach roughly 100 hard and 200 easy. | Skim | 0.5–1 | Must |
| T7 | **Scan and photo versions.** Each document rendered as a scanned (image-only) PDF and as a phone-style photo: rotation, skew, blur, shadow, crop, JPEG artifacts. | Every positive exists as text PDF, scanned PDF and photo, with the input type in the manifest. | Skim | 0.5 | Must |
| T8 | **OCR rules backend.** Tesseract rotation fix, blur score (Laplacian variance), OCR with word positions reusing T4's same-row logic, OCR confidence for readability. | Full evaluation on the synthetic set, reported by input type. | Walkthrough | 1–1.5 | Must |

## Phase 2 — Models (Nov 4 – 8)

| # | Task | Done when | Review | Hours | Priority |
| --- | --- | --- | --- | --- | --- |
| T9 | **Model shortlist.** Claude researches current vision models in Ollama: sizes, licenses, origin (procurement question). | Tabeen approves the shortlist. | — | 0.25 | Must |
| T10 | **Vision-model backend.** Ollama over HTTP, page 1 only, compact JSON checked against the contract, timeout, model details read from the server. | 20-item benchmark on the Mac for each small candidate; one picked; full run on the Mac. | Walkthrough | 1–1.5 | Must |
| T11 | **Spark session 1.** Claude writes a runbook; Tabeen runs it. Setup, 20-item benchmark per large model, parallel-request test, image-resolution check. Needs T5, T7 and T10 done, so aim for Nov 5–6. | Measured seconds per item; 32B vs 72B decided. | — | 1 slot + 0.25 | Must |
| T12 | **Spark full runs.** About 600 synthetic items, resumable, mostly unattended. | Complete results file and report. | — | 2–5 slots + 0.5 | Must |

## Phase 3 — App (Nov 6 – 10)

| # | Task | Done when | Review | Hours | Priority |
| --- | --- | --- | --- | --- | --- |
| T13 | **App skeleton.** FastAPI JSON API plus a React front end (decision 23), Docker Compose (API, front end, Postgres; Ollama runs natively on the Mac), Alembic first migration, seed file with 2 agencies, their settings and caseworkers. | `docker compose up` serves the React app talking to the API; the migration applies cleanly. | Skim | 1–2 | Must |
| T14 | **Applicant upload flow.** Per-adult slots by required year, several files per slot, fast check, one warning per issue (decision 11), upload anyway or block per agency setting, replacements logged, application date never changes. | Demo path works for: good NOA, wrong year, missing page, blurry photo, a T4. | Skim on UI, Walkthrough on verdict-to-warning logic | 1–1.5 | Must |
| T15 | **Background thorough check.** Job table and one worker; flag when fast and thorough checks disagree. | A job runs after upload and its result shows for the caseworker. | Walkthrough | 0.5 | Conditional on T12 results |
| T16 | **Caseworker side.** Login with hashed passwords, queue oldest first, flagged documents with verdict, year, reasons and agreement, override with a required note, audit log. | Agency-isolation test passes; an override without a note is rejected; every verdict and override writes an audit row. | Walkthrough on isolation and audit, Skim on UI | 1–1.5 | Must |

## Phase 4 — Story (Nov 10 – 11)

| # | Task | Done when | Review | Hours | Priority |
| --- | --- | --- | --- | --- | --- |
| T17 | **Real held-out evaluation.** Tabeen runs T3 in aggregate-only mode on his own documents, outside the repo and without Claude. | Counts recorded; nothing else leaves the machine. | — | 0.5 | Must |
| T18 | **Write-up, demo script, slides.** Claude drafts; Tabeen edits. | Results reported by input type, synthetic and real kept apart, time saved stated as a hypothesis. | — | 2–3 | Must |

## Still to do after Spark session 3 (added Nov 11)

| Task | Who | When |
| --- | --- | --- |
| Decide: present in person or submit a file (3 minutes in all, either way) | Tabeen | Before Nov 12 |
| Rehearse the 3-minute talk with the deck (`data/presentation/Lintel-3min.pptx`, script in its notes; [presentation-3min.md](presentation-3min.md)); record it if submitting a file | Tabeen | Before Nov 12 |
| Ask the organizer Q4: how the judges score Spark use | Tabeen | Before Nov 12 |
| Oddities a to c from session 3 (results.md, "The caseworker side"): fix or leave | Tabeen decides; Claude builds | — |
| Spark cleanup: `~/lintel-s2`, `~/Downloads/lintel-s2.zip` and `lintel-s2-nov4.zip`, `~/Desktop/lintel-s2-results.tgz` and `lintel-s3-results.tgz`, the two PDFs, `~/Videos/Screencasts/*.webm`. Revoke the Open WebUI API key. Whether the account was signed out on Nov 10: unconfirmed. | Tabeen | After the hackathon (needs Spark access) |

## After Nov 12 (or if time)

Full per-adult checklist, agency settings screen, multi-document page notes, 72B model if dropped, CI, checking the Proof of Income Statement (filed unchecked since decision 78), cloud deploy in a Canadian region.

## Open questions and the task each one blocks

| Question | Blocks | Needed by |
| --- | --- | --- |
| Better reassessment samples (placeholder data) | Not blocking; T5 starts with the current structure | — |
| Vision-model shortlist | T10 | Nov 4 |
| React details: TypeScript or JavaScript, UI component kit, login sessions | T13 | Nov 6 |
| Private applicant link; how student status is captured; Proof of Income; no-NOA path; does the application date hold indefinitely | T14, T16 | Nov 6 |
| Alberta, Saskatchewan and BC completeness rules; public demo link and budget | Not blocking for Nov 12 | — |
