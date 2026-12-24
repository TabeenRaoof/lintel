# Build Plan — NOA Upload Verification

Oct 28, 2026 · @Tabeen Raoof

> **Status:** the starting brief, written before the build and kept as written. Its open questions were settled, or kept open on purpose, in [docs/decisions.md](docs/decisions.md), which wins wherever the two differ.

## Purpose

This is the starting brief for Claude Code in VS Code: read it, refine the scope and task breakdown with Tabeen, then implement.

- It is self-contained. The companion Feature Spec (NOA Upload Verification) holds the full requirements; the essentials are repeated here because Claude Code cannot read that doc.
- **Working agreement (confirm with Tabeen):** ask clarifying questions rather than assume; reason from first principles; be direct about problems.
- **Defensibility is a goal, not a nicety.** Tabeen must be able to explain every line of the core verification logic in interviews. Scaffolding, UI and boilerplate can be generated; the core rules, the verification interface and the evaluation scripts are built with him step by step, explained as you go.
- **Code style:** keep his voice — verbose inline comments, logic built up progressively before abstracting, simple readable Python. Improve security and error handling without changing the style. Pitch explanations at a beginner-to-intermediate Python level.

## Review findings (Oct 28)

Verdict: the plan is technically sound and viable at reduced scope, with two design corrections that change the pipeline (rows 1 and 2). Every row below is reflected in the sections that follow. Status says how sure we are: Verified means checked against a source; Likely means reasoned but unchecked; Unknown means explore during the build.

| # | Finding | Change in this plan | Status |
| --- | --- | --- | --- |
| 1 | NOAs downloaded from CRA My Account are probably text-based PDFs. For those, extracting the text layer gives a near-instant, near-perfect check with no OCR and no model. | Text-layer branch added as step 1 of the pipeline; OCR and the vision model handle only images and scanned PDFs. | Likely. Verify: open your own My Account NOA and check whether the text can be selected. |
| 2 | Sending a 2–4 page NOA through the vision model multiplies latency and Spark time by the page count. The earlier Spark estimate silently assumed one image per document. | The model sees page 1 only (type and year are there). Completeness is checked from all pages' text and the page count. The Spark estimate now states this assumption. | Design decision. |
| 3 | Ontario's simplified RGI rule (O. Reg. 316/19) verifies net income from line 23600 of the NOA or a Proof of Income Statement. That gives a concrete completeness rule: the page showing line 23600 must be present. | Proposed completeness definition added. | Verified for Ontario. Unknown for Alberta, Saskatchewan and BC. |
| 4 | The same regulation makes the Proof of Income Statement an accepted equivalent, so a real product must accept it. | Stays a stretch goal for Nov 12; recorded as required for the product. | Verified for Ontario. |
| 5 | Ontario RGI is reviewed every 12 months with fresh NOAs from every household member. Annual reviews, not new applications, are the volume driver. | Business note; worth one line in the demo. | Verified for Ontario. |
| 6 | Ontario directives have an alternate path when no NOA exists (first-year move-in, approximated income). | Added as an open product question: is an "I don't have an NOA" route needed? | Verified in directives; conflicts with "upload is compulsory". Confirm against your client experience. |
| 7 | Tax-year extraction is the hardest sub-problem: an NOA shows several years (tax year, date issued, RRSP limit year, carry-forwards). | Year is anchored on the "Tax year" label; synthetic data must include these confusers; year accuracy is reported on its own. | Likely. Verify the label and layout on your own NOA. |
| 8 | Phone photos arrive as one image per page, but the slot design assumed one file. | A slot accepts several files; each page gets its own sharpness score. | Design change. |
| 9 | A vision model's self-reported confidence is not calibrated and must not drive decisions. | Replaced by agreement between backends; the self-report is kept but labeled uncalibrated. | Design change. |
| 10 | Readability needs a deterministic, explainable method. | Blur score (Laplacian variance) plus OCR confidence per page; thresholds tuned on the synthetic set; the model's opinion is secondary. | Design decision. |
| 11 | A 7B model on 2–4 pages on the Mac likely misses the 5–10 s target, and latency must exclude upload time. | Fast tier = text or OCR rules + blur score + small model on page 1 only; latency measured from file received to verdict. | Estimate. Confirm with the first benchmark. |
| 12 | Don't inherit Qwen2.5-VL from the paper; current open models (Qwen2.5-VL 7B/32B, Qwen3-VL, Gemma 3) should compete in the 20-image benchmark. Licenses: Qwen2.5-VL 7B and 32B are Apache 2.0; the 72B uses the Qwen license (commercial use allowed under 100M monthly users); the 3B is research-only. | Model choice is an open engineering question settled by the benchmark. | Licenses verified; model pick open. |
| 13 | Ollama is officially supported on DGX Spark: NVIDIA's own playbook installs it and pulls qwen2.5-vl:7b. Install needs sudo; whether students get sudo and whether models persist between slots is unknown. | Added to the organizer questions; vLLM (also in NVIDIA's playbooks) is the fallback engine. | Verified (support). Unknown (sudo, persistence). |
| 14 | Ollama may downscale images, which can hurt small-text legibility and year reads on photos. | Checked in Spark session 1; if year misreads cluster on photos, try vLLM with a higher max-pixels setting. | Unknown. Test. |
| 15 | Synthetic NOAs must not reproduce the Government of Canada and CRA wordmark and logo, which are protected official marks. | Generator matches layout, field labels and fonts with a placeholder header. Guardrail added. | Likely; not legal advice. |
| 16 | Some public-sector clients may have procurement sensitivities about a Chinese-origin model even when self-hosted (no data leaves). | Business question; keeping a Gemma or Llama option in the benchmark preserves the choice. | Unknown. Explore. |
| 17 | The two-tier design is justified only if the large model beats the small one on hard negatives. | The evaluation decides; if not, the thorough tier is dropped and the product gets simpler. | Decided by evaluation. |
| 18 | Applicants with worse phones will get more "unreadable" warnings, a fairness concern for a public-agency client. | Warn-don't-block already mitigates; results are reported by input type (text PDF, scan, photo). | Design note. |
| 19 | The hour budget (18–25 h) is at or over the available time (16–32 h). | Realistic Nov 12 deliverable stated in the timeline; the cut order applies early. | Assessment. |
| 20 | Production notes beyond the hackathon: a private link is weak applicant authentication (real portals use accounts); GPU availability in Canadian cloud regions is unverified. | Noted; no change for Nov 12. | Unknown. |
| 21 | Whether existing portals already check document type at upload is unknown. It doesn't change the project but limits novelty claims. | Check before the write-up. | Unknown. Explore. |

## Context and constraints

The build targets the SFBU NVIDIA DGX Spark Hackathon: solo, 1–2 hours a day, final presentation on Nov 12, 2026.

| Item | Detail |
| --- | --- |
| Registration deadline | Nov 2, 2026 |
| DGX intro and demo | Nov 2, 12:00–1:00 PM, Makerspace Room 207 |
| Hackathon | Nov 3–12, 2026; expanding existing projects is allowed |
| Final presentation | Nov 12, 12:00–1:00 PM, LRC |
| Team | Solo |
| Time | 1–2 hours a day, roughly 10–20 hours in the hackathon window plus prep from Oct 28 |
| Local machine | Apple M2 Max Mac, 32 GB RAM, Docker installed |
| Shared GPU | SFBU DGX Spark: 128 GB unified memory, 273 GB/s bandwidth, booked in one-hour slots |

**Framing:** we are the vendor of a housing-application portal for Canadian social-housing agencies, adding a built-in feature. The portal itself is a minimal stand-in, built only as far as the feature needs. It has a fictional name and generic look, and never imitates any real vendor's product.

## What we're building

When an applicant uploads a CRA Notice of Assessment (NOA), the portal checks within seconds that it is an NOA for a required tax year, complete and readable, and warns them if not; caseworkers review every result.

The need comes from Tabeen's years as a Technical Account Manager for Canadian housing agencies (Ontario, Alberta, Saskatchewan, BC); two agencies confirmed it. The goal is a stand-out portfolio project for software engineering and forward-deployed engineering roles, demoed at the hackathon.

**Decided requirements:**

1. **Documents:** NOA, with a Notice of Reassessment as the same class. English only. Fraud detection, name matching, income extraction and other document types are out of scope.
2. **Who:** every household member 18+ who is not a full-time student provides NOAs.
3. **Years:** for an application in year Y, NOAs for Y−1 and Y−2 (2024 and 2025 in 2026). Proposed, not final: an early-year window that also accepts Y−2 and Y−3 before an agency-set cutoff date.
4. **Four checks:** document type, tax year, completeness, readability. Fix image rotation before checking.
5. **Two tiers:** a fast check at upload (target 5–10 s, to confirm by benchmark) drives the applicant's warning; a slower, thorough check runs in the background for the caseworker. Disagreement between tiers is flagged.
6. **Warn, don't block, by default:** the applicant can upload anyway and the document is flagged. Agencies can switch to block in settings.
7. **Application date is preserved:** a flagged document replaced later keeps the original application date in the housing queue.
8. **Reassessments:** if an NOA and a reassessment exist for the same year, the reassessment is current and the pair is flagged. Proposed: a second upload for the same year replaces the first, logged.
9. **Multi-document PDFs:** accepted, with a note to the caseworker on which pages are the NOA.
10. **Caseworker screen:** queue sorted oldest first; per adult, two NOA slots with verdict, detected year, reasons and confidence; accept or override with a required note; full audit log.
11. **Agency settings:** valid document classes, year rule, warn or block.
12. **Access:** simple caseworker login, passwords hashed; a caseworker sees only their own agency's applications.
13. **Hosting rules:** self-hosted model only, documents never sent to a third-party AI provider; production would run in a Canadian cloud region; 7-year retention.

## Architecture

One FastAPI application with a background worker, Postgres and a separate inference container, all run with Docker Compose. Proposed starting point; refine with Tabeen.

```text
Applicant browser ──upload (1..n files per slot)──▶ FastAPI app
                                                      │
                                                      ├──▶ Verifier, fast tier (synchronous)
                                                      │      1. PDF with text layer? → extract text → rules
                                                      │      2. else render pages → fix rotation → blur score → OCR → rules
                                                      │      3. small model on page 1 only (class, year)
                                                      │◀──── verdict + warning ─────────────────────────
                                                      ├──▶ Postgres (applications, results, audit log)
                                                      ├──▶ File storage (local volume)
                                                      └──▶ Job table ──▶ Worker ──▶ thorough tier: large model on page 1 via Ollama
Caseworker browser ──login──▶ FastAPI app ──▶ queue, per-adult checklist, agreement flags, overrides
```

**Verification pipeline (both tiers share steps 1–3):**

1. If the file is a PDF with a text layer, extract the text and apply the rules. No OCR, no model. Expected to cover most My Account downloads (verify, see finding 1).
2. Otherwise render each page to an image, fix rotation, compute a blur score, run OCR and apply the rules.
3. The rules: document class from key phrases ("Notice of assessment", "Notice of reassessment", "T4", and so on); tax year from the text after the "Tax year" label; completeness from whether line 23600 appears on any page; readability from blur score and OCR confidence.
4. The vision model sees page 1 only and returns class and year. The fast tier uses the small model, the thorough tier the large one.
5. Agreement between rules and model is the confidence signal; disagreement is flagged for the caseworker.

| Component | Choice | Why |
| --- | --- | --- |
| Web app | FastAPI, server-rendered Jinja templates plus HTMX | Production-credible without the hours a React frontend costs (open question: React wanted?) |
| Database | Postgres, schema changes via Alembic | Tabeen has used Alembic in production |
| File storage | Local Docker volume in development; S3/GCS in a cloud deploy | Swap via configuration |
| Background jobs | A Postgres job table plus one worker process | Avoids adding Redis and Celery |
| Inference | Ollama container over HTTP, URL set by environment variable | Same code runs the model on the Mac, the Spark or a cloud GPU |
| Verification | One internal interface with swappable backends: rules, small model, large model | The key design boundary; lets evaluation compare them on equal terms |
| Delivery | Docker Compose locally; GitHub Actions runs tests and builds images | One-command demo |
| Cloud deploy | Canadian region, after the hackathon | Out of scope for Nov 12 |

The live demo runs on the Mac with the small model. Spark results appear as evaluation numbers, not in the live demo.

## Data model

Starting entities only; refine with Tabeen before writing migrations.

| Entity | Key fields | Notes |
| --- | --- | --- |
| Agency | name, province | Every query is scoped by agency |
| AgencySettings | valid classes, early-year window on/off, cutoff date, warn or block | One row per agency |
| Caseworker | agency, username, password hash | Simple login |
| Application | agency, application date, status, private applicant link token | Application date never changes after submission |
| HouseholdMember | application, name, is adult, full-time student (declared), student status verified | Students 18+ are exempt |
| DocumentSlot | member, required tax year | Two per required adult |
| Document | slot, uploaded at, replaced by, input type (text PDF, scanned PDF, photo) | One logical document; replacements kept, not deleted |
| DocumentFile | document, page order, file path, blur score, OCR confidence | One row per uploaded file or rendered page |
| CheckResult | document, tier, backend, source (text layer, OCR rules, model), class, tax year, year ok, complete, readable, NOA pages, issues, model self-report, latency | One per tier per document |
| Agreement | document, rules vs model agree, fast vs thorough agree | Derived; the honest confidence signal shown to caseworkers |
| Override | check result, caseworker, decision, note | Note is required |
| AuditLog | actor, action, target, before, after, timestamp | Written for every verdict, override and replacement |
| Job | document, tier, status, attempts | Drives the worker |

## Verification contract

Every backend (rules, small model, large model) takes the document plus the slot's required year and returns the same result shape, so the app and the evaluation treat them identically.

```json
{
  "source": "text_layer | ocr_rules | vlm",
  "backend": "rules | qwen2.5vl-7b | ...",
  "document_class": "noa | reassessment | other_cra | other | unreadable",
  "looks_like": "T4 slip",
  "tax_year": 2024,
  "year_ok": true,
  "complete": true,
  "noa_pages": [1, 2],
  "readable": true,
  "page_blur_scores": [412.0, 388.5],
  "issues": ["wrong_year"],
  "model_self_report": 0.93,
  "latency_ms": 4200
}
```

- Every backend returns this shape; `source` records how the answer was reached.
- `year_ok`, `complete` and `readable` are computed in plain code from `tax_year`, the page texts and the blur scores, never by the model.
- `model_self_report` is the model's own number. It is uncalibrated and never drives a decision; the confidence shown to caseworkers is agreement between backends.
- Models are asked for compact JSON only, about 30 output tokens, because generation speed dominates latency. They see page 1 only.
- Each issue code maps to one plain-language warning; the wording per issue is an open question, with a generic message as fallback.

## Data plan

All training and test data in the repo is synthetic; real NOAs stay outside it.

| Set | Source | Size target | Where it lives |
| --- | --- | --- | --- |
| Synthetic positives | NOAs generated with fake names, addresses, amounts and years, layout matched to CRA's public sample NOA and Tabeen's own NOAs; rendered as PDFs and phone-style photos (skew, blur, shadows, crops, rotation) | \~300 | Repo, gitignored output folder |
| Hard negatives | Other CRA documents (T4, T1, GST/HST and CCB notices; blank T4/T1 forms are public on canada.ca), wrong-year NOAs, single pages | \~100 | Repo, gitignored |
| Easy negatives | RVL-CDIP document images (check the license before any public demo) | \~200 | Repo, gitignored |
| Real held-out set | Tabeen's and his wife's NOAs plus household documents, photographed in varied conditions | 10–20 photos | Outside the repo and the Claude Code workspace |

**Generator rules:**

- Every image of every class gets the same "SPECIMEN" stamp in the same position, so the stamp can't become a shortcut the model learns.
- The generator cannot output unstamped documents, and the generated set is never published.
- Real NOAs are used only as a visual layout reference by Tabeen; no real values are copied into templates.

## Evaluation plan

Three backends are compared on the same synthetic test set; the real held-out set is reported separately as a small sanity check.

**Backends:**

1. Text-layer rules, for PDFs with a text layer. Expected near-perfect; reported separately because no model is involved.
2. OCR rules baseline on rendered pages (Tesseract by default; test it on skewed phone photos early). Runs on the Mac.
3. Small vision model on page 1, chosen by the 20-image benchmark among Qwen2.5-VL 7B, Qwen3-VL and Gemma 3. Runs on the Mac.
4. Large vision model on page 1 (Qwen2.5-VL 32B and/or 72B, or the Qwen3-VL equivalents). Runs on the DGX Spark as the thorough tier.

| Metric | Definition | Target |
| --- | --- | --- |
| False-rejection rate (primary) | Real NOAs that get a warning | under 2% |
| Miss rate | Non-NOAs or wrong-year NOAs that pass with no warning | under 2% |
| Tax-year accuracy | Detected year matches the true year | 99% or higher |
| Fast-check latency | 95th-percentile upload-to-verdict time | 5–10 s, confirm after benchmark |

**Honest reporting:**

- Synthetic and real results are never pooled.
- Results are reported by input type (text PDF, scanned PDF, photo), because text PDFs will flatter every backend.
- Tax-year accuracy is reported on its own, including the confuser cases (date issued, RRSP limit year).
- Rule of thumb: with zero errors, about 150 test items are needed to claim a rate under 2% at 95% confidence. The 2% targets are therefore measured on synthetic data; the 10–20 real photos cannot support a percentage and are reported as counts.
- A model is used in the product only where it beats the rules on false rejections; the thorough tier survives only if the large model beats the small one on hard negatives.
- Caseworker time saved is a hypothesis, not a measured result.

## DGX Spark compute plan

Estimate: 5–8 one-hour sessions for both 32B and 72B, or 3–5 if only one is kept after the first benchmark.

- The Spark runs only the large-model evaluation: one model call per document (page 1 only), about 600 calls for the synthetic set. If all pages were sent, time would scale with the average page count.
- Real NOAs never go on it.
- Expected time per call with \~30-token JSON output: 72B ≈ 10–25 s, 32B ≈ 4–10 s. Generation is capped by 273 GB/s memory bandwidth (72B near 5 tokens/s, 32B near 13 tokens/s) and image prefill adds a few seconds; real throughput sits below the theoretical cap.
- Session 1 (setup, 20-image benchmark per model, a parallel-request test and an image-resolution check) replaces these estimates with measured numbers.

| Task | 72B | 32B |
| --- | --- | --- |
| Setup, model downloads, 20-image benchmark | 1–2 sessions, shared | 1–2 sessions, shared |
| One full run of \~600 images | \~1.7–4.2 h | \~0.7–1.7 h |
| One rerun after a prompt fix | same again | same again |
| Buffer for crashes and lost slots | 1 session | 1 session |

**Requirements for the evaluation script (build these before the first slot):**

1. Identical script and Ollama API on the Mac and the Spark; fully debugged on the Mac with the 7B first.
2. Each result row written to disk as soon as it completes; a restart resumes from the last finished image.
3. A `--limit` option for the 20-image benchmark, and an option to send several requests in parallel to test throughput.
4. Model name, quantization and runtime settings recorded with every row, verified from the server's startup log rather than config files.

**Ask the organizers:** is sudo available and what is preinstalled (Ollama, Docker); do models persist between sessions; can slots be booked back to back; can a job keep running after a slot ends; can a laptop reach the Spark over the network for a live demo.

## Timeline and hour budget

The budget is at or over the available time (about 16–32 hours from Oct 28 to Nov 12), so the cut order below is part of the plan, not a fallback. Realistic Nov 12 deliverable: the data generator, the evaluation (text-layer and OCR rules plus one small and one large model), the applicant upload flow with warnings, and a caseworker list with override. The full per-adult checklist, the agency settings screen and CI are likely to land after the hackathon.

| Phase | Dates | Work |
| --- | --- | --- |
| Prep | Oct 28 – Nov 2 | Register (deadline Nov 2); refine scope; repo skeleton with Docker Compose; start the data generator; evaluation script working on the Mac |
| Data and baselines | Nov 3 – 5 | Finish generator and test sets; rules baseline; 7B evaluation on the Mac |
| Spark runs | Nov 4 – 8 | Session 1 benchmark, then full runs; decide 32B vs 72B |
| App | Nov 6 – 10 | Upload flow with warnings; caseworker queue, checklist and overrides; settings |
| Story | Nov 10 – 11 | Results write-up, demo video, slides |
| Present | Nov 12 | 12:00–1:00 PM, LRC |

| Work item | Estimated hours |
| --- | --- |
| Data generator and augmentation | 4–6 |
| Rules baseline | 2 |
| Evaluation script and 7B run on the Mac | 3–4 |
| App, including Compose, migrations, login and CI | 7–10 |
| Write-up, demo video, slides | 2–3 |
| Spark sessions | 5–8 slots, mostly unattended run time |

**Cut order if time slips (first to go first):**

1. The 72B model
2. Page-level notes for multi-document PDFs
3. Agency settings screen (use a seed file instead)
4. Caseworker screen reduced to a flagged list with override
5. CI pipeline

Never cut: the evaluation, honest reporting of results, or the privacy guardrails.

## Guardrails

These are hard rules for Claude Code throughout the build.

1. **Real NOAs never enter the repo or the Claude Code workspace.** Claude Code must not open, read or view them: anything it reads is sent to a third-party model, which breaks the spec's own privacy rule. Tabeen runs the real-set evaluation himself with a script that writes only aggregate counts.
2. **No real personal data anywhere in code, fixtures, logs, screenshots or commits.** Synthetic documents use invented names, addresses and amounts.
3. **Real NOAs never go on the DGX Spark** (a shared university machine).
4. **Every synthetic document carries the SPECIMEN stamp**; the generator has no unstamped mode, and generated data is gitignored and never published.
5. **No third-party AI APIs for documents** in the product code. Inference goes only through the self-hosted Ollama service.
6. **No real vendor names, screens or branding.** The portal has a fictional name and a generic look.
7. **No secrets in the repo.** Configuration and passwords come from environment variables; a sample env file holds placeholders only.
8. **Agency isolation in every query.** Each caseworker query is filtered by their agency, with a test proving one agency cannot see another's applications.
9. **No Government of Canada or CRA wordmark, logo or other official marks in synthetic documents.** The generator matches layout, field labels and fonts and uses a placeholder header.

## Open questions to settle before coding

**Product (Tabeen decides):**

- [ ] Early-year window: adopt it, and with what default cutoff date?
- [ ] Warning wording: one generic message, or one per issue code? If per issue, the exact text for each.
- [ ] Completeness rule: proposed, the page showing line 23600 (net income) must be present. Confirm for Ontario; check what Alberta, Saskatchewan and BC agencies rely on.
- [ ] Is a Proof of Income Statement accepted by your clients? Ontario's regulation allows it; it stays stretch for Nov 12.
- [ ] Was there a path for applicants without an NOA (first-year move-in, approximated income), or was upload truly compulsory everywhere?
- [ ] How does an applicant get back to their application? Proposed: a private link per application (demo only; real portals use accounts).
- [ ] If a correct NOA never arrives, does the original application date hold indefinitely?
- [ ] How is full-time student status captured? Proposed: the applicant declares it and the caseworker verifies.
- [ ] A fictional name for the portal.
- [ ] Do existing portals already check document type at upload? Affects novelty claims only.
- [ ] Does a Chinese-origin model raise procurement concerns for public-sector clients, even self-hosted?

**Engineering:**

- [ ] Server-rendered pages with HTMX, or React?
- [ ] Which vision models enter the 20-image benchmark (Qwen2.5-VL 7B/32B, Qwen3-VL, Gemma 3)?
- [ ] OCR engine for the rules baseline (Tesseract by default); test it on skewed phone photos early.
- [ ] Does Ollama's image handling keep small text legible? If not, vLLM with a higher max-pixels setting.
- [ ] Is a public demo link wanted after the hackathon, and with what monthly cloud budget?
- [ ] Which parts of the code does Tabeen want to write himself, and which can be generated?

**Logistics:**

- [ ] Register before Nov 2.
- [ ] Spark: is sudo available, what is preinstalled, do models persist between sessions, can slots be booked back to back, can jobs outlive a slot, can a laptop reach the Spark over the network?
- [ ] Confirm prep before Nov 3 is allowed (expanding existing projects is).

## First steps for Claude Code

No code until steps 1–3 are done and Tabeen approves the plan.

1. Read this plan in full and restate the goal and the guardrails in a few lines, so Tabeen can confirm the understanding.
2. Work through the open questions with Tabeen, a few at a time, and record each answer in a decisions log in the repo (for example `docs/decisions.md`).
3. Propose a refined scope and an ordered task list sized to the hour budget, each task with a done-when check, marked as "Tabeen writes" or "generated, Tabeen reviews."
4. Set up the repo: folder layout, Docker Compose (app, worker, Postgres, Ollama), sample env file, gitignore covering generated data and any local-only folders, and a README with the one-command start.
5. Build in this order: evaluation script and verification interface, then data generator, then rules baseline and 7B run, then the app. The evaluation exists first because every later decision depends on its numbers.
6. Keep a short progress note in the repo after each session: what was done, what was decided, what's next.
