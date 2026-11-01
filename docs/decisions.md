# Decisions log

Every product and engineering decision, who made it, and why. Newest at the bottom.

Status: **Decided** = confirmed by Tabeen. **Proposed** = suggested, awaiting a yes or no. **Open** = not answered yet.

## 2026-10-31

| # | Topic | Decision | Why | Status |
| --- | --- | --- | --- | --- |
| 1 | Who writes the code | Claude writes all code, including the core verification logic; Tabeen reviews. Core logic is written in small, commented pieces and walked through, so every line can be explained in an interview. | Tabeen's choice. Keeps the defensibility goal from the Build Plan. | Decided |
| 2 | Where Ollama runs on the Mac | Ollama runs natively on the Mac, not in Docker. The app and worker containers reach it at `OLLAMA_URL=http://host.docker.internal:11434`. An Ollama container exists only in a Compose profile for Linux GPU hosts (DGX Spark). | Docker Desktop on Apple Silicon gives containers no GPU access, and the Docker VM has about 8 GB of memory, so a vision model in a container would run on CPU and miss the latency target. Code stays the same everywhere; only the URL changes. | Decided |
| 3 | Hackathon registration | Registered (deadline was Nov 2). | | Decided |
| 4 | Text-layer branch | Kept as step 1 of the pipeline. Tabeen's My Account NOA PDF has selectable text. | Confirms Build Plan finding 1: text PDFs can be checked without OCR or a model. | Decided |
| 5 | Tax year extraction | The NOA has a literal "Tax year" label; year extraction anchors on that label, not on any year found on the page. In CRA's public sample it sits in a "Notice details" box at the top right of **every** page. | Confirms Build Plan finding 7. Other years on the page (date issued, RRSP limit) are confusers. | Decided |
| 6 | NOA length | NOA length varies: the more complex the return, the more pages. Tabeen's are 3–4 pages; CRA's sample is 2. In the sample, line 23600 is on page 2 under "Tax assessment". So completeness cannot be a fixed page count. | Needed for the completeness check. See row 15 for the proposed rule. | Decided |
| 7 | Early-year window | Adopted. Default cutoff June 1, editable per agency. Slot shape: slot A always requires Y−2; slot B requires Y−1, or Y−3 before the cutoff. For 2026: slot A = 2024; slot B = 2025, or 2023 before June 1. | NOAs are issued after the April 30 filing deadline, so early-year applicants usually have no Y−1 NOA yet. Without the window they would all get a false "wrong year" warning, and false rejections are the primary metric. | Decided |
| 8 | Portal name | **Lintel**. "Easy Tenant" is already used by real products in the same space (see note below). The working folder keeps its name `easy_tenant`. | Guardrail 6: no real vendor names. A lintel is the beam over a doorway; short, generic, and no housing-software match found. | Decided |
| 9 | Python version | Pin Python 3.12 with uv (the Mac default is 3.14). | Image and PDF libraries have the most reliable prebuilt packages on 3.12. | Decided (no objection) |
| 10 | Early-year cutoff reference date | The June 1 cutoff is checked against the **application date**, not the upload date. Example: applied May 20, uploads a 2023 NOA on June 10 → accepted. | Consistent with the rule that the original application date is preserved. | Decided |
| 11 | Applicant warning wording | One message per issue code. Claude drafts each from the spec's generic text; Tabeen edits. The generic message stays as the fallback. | The spec's edge cases already need specifics: the year found, a request for all pages, retake tips, what the document looks like. | Decided |
| 12 | Version control | Git repo in this folder, branch `main`. Claude makes the commits; Tabeen handles GitHub (private repo until the hackathon). | Tabeen's choice. | Decided |
| 13 | Commit safety net | `.gitignore` excludes every PDF and image by default, plus `data/`, `reference/` and `.env`. Exceptions are added one at a time, each with a reason. | Guardrails 1, 2 and 4: a real NOA dropped in by mistake must not reach git. | Decided |

### Findings from CRA's public sample NOA (2026-10-31)

Tabeen shared CRA's public sample NOA (SAMPLE watermark, placeholder name, masked SIN). It is a layout reference only and contains no real personal data.

| # | Finding | Effect on the build | Status |
| --- | --- | --- | --- |
| 14 | **The text layer puts labels and values apart.** Extracted text reads "Tax year / Date issued / 2024 / Mar 13, 2025", not "Tax year 2024". On page 2 it reads "Social insurance number / Tax year / XXX XXX XXX / 2024". Taking "the line after the label" would return the wrong field. **But word positions line up exactly:** with PyMuPDF, "Tax year" and "2024" share y = 110.4, and "Date issued" and "2025" share y = 132.0. The sample also has 4-digit street numbers ("1234", "5678") that a naive "any 4-digit number" search would pick up. | Year extraction uses word positions: find the two-word label "Tax year" (not just "Tax", which also starts the "Tax assessment" heading), then take the 4-digit value on the same row to its right, within a plausible year range. Cross-check against the body sentence "We assessed your 2024 income tax and benefit return". Disagreement becomes an issue, not a guess. | Verified with PyMuPDF on the CRA sample |
| 15 | **Completeness rule.** Each page has a "Page N" marker but no "of M" total, and line 23600 is on page 2. Rule: page 1 is present, line 23600 appears on some page, and the page numbers found have no gaps. A missing trailing page can't be detected, but agencies need line 23600, not the extra pages. The gap check only uses pages where a "Page N" marker was found. | Completeness check in the rules. Matches "don't be too strict" in the spec. | Decided |
| 16 | **Form code.** Page 1 ends with "T451 E (19)X": T451 is the NOA form number and "E" means English. PyMuPDF reads it from the text layer. | Extra signal for the document-type rule, never the only one. Unknown whether a Notice of Reassessment uses the same code: the bottom of page 1 is cut off in the reassessment screenshot. | Verified for NOA; unknown for reassessment |
| 17 | **Most pages repeat "Notice details" with the tax year, but not all.** On the reassessment sample, pages 1–3 have it, while page 4 ("More information") has neither the box nor a tax year, only "Page 4". | Pages are tagged with their year where one is printed. A page without a year still belongs to the NOA if its "Page N" continues the sequence. This finds the NOA pages in a multi-document PDF and flags an upload that mixes years. | Corrected after the reassessment sample |
| 18 | **Official marks.** The sample carries the CRA signature, the Canada wordmark and a "Commissioner of Revenue" signature. | The generator copies the layout, labels and fonts, but replaces the header and wordmark with a placeholder (guardrail 9). | Decided |

### Findings from a Notice of Reassessment found online (2026-10-31)

Tabeen found a 4-page reassessment on a public website (tax year 2013) and shared screenshots. The name on it may be fictional, but as a precaution **only its structure is recorded here**: no names, addresses or amounts, and the images are not stored in the project. Better samples with placeholder data are to come.

| # | Finding | Effect on the build | Status |
| --- | --- | --- | --- |
| 19 | **Reassessment wording.** Page 1 title "Notice of reassessment"; body "We reassessed your 2013 income tax and benefit return and recalculated your balance." Page 2 heading "Tax reassessment". The summary table has two amount columns, "$ Amount on last assessment" and "$ Final amount" (the NOA has one). Same "Notice details" box with "Tax year" and "Date issued". | Document-type rule tells NOA and reassessment apart by title and body phrase. Generator renders both layouts. Year extraction from finding 14 works unchanged. | Observed on one sample |
| 20 | **Line numbers changed format.** This 2013 notice uses 3-digit line numbers (net income is line 236). CRA moved to 5-digit line numbers (23600) starting with the 2019 tax year. | Required years are always 2019 or later, so the completeness rule looks for line 23600 next to "Net income". An old 3-digit notice fails the year check anyway. Generator uses 5-digit lines only. | Likely (format change from memory; consistent with both samples) |
| 21 | **Date issued can be years after the tax year** (here, 8 years). | Generator includes large tax-year / date-issued gaps as year confusers. | Observed |

## 2026-10-31 (continued)

| # | Topic | Decision | Why | Status |
| --- | --- | --- | --- | --- |
| 22 | Task list | [docs/tasks.md](tasks.md) approved "for now"; changes discussed as they come up. | | Decided |
| 23 | Front end | **React**, with FastAPI serving a JSON API. Adds roughly 0.5–1 h of review to T13. Still open, needed by T13 (Nov 6): TypeScript or JavaScript, which UI component kit, and how login sessions work. | Tabeen's choice. | Decided (details open) |
| 24 | Easy negatives | **Both** sources if possible: a ~200-image RVL-CDIP subset, plus locally generated negatives (blank pages, letters and invoices with made-up data) and ~20 photos Tabeen takes of everyday things with nothing personal in them. Fallback if RVL-CDIP is impractical (license or download size): local only. RVL-CDIP images stay in gitignored `data/` and never appear in slides, screenshots or the demo, since they come from real legal records. | Local negatives match the actual problem ("a blank page or a photo of something else"); RVL-CDIP adds real office documents. | Decided |
| 25 | Backends report facts; one function judges | A backend only fills in what it observed (type, year, pages, sharpness). `decide_issues()` in `decide.py` is the only place that turns observations into issue codes, and `verify_document()` is the single entry point for the app and the evaluation. So backends don't receive the slot's accepted years, a small change from the Build Plan's contract. | Every backend is judged by identical rules; the evaluation measures exactly what the app decides; the warning logic sits in one function that can be read and defended. | Decided (T2 approved) |
| 26 | Issue codes and who sees them | Applicant and caseworker: `not_noa`, `wrong_year`, `year_not_found`, `mixed_years`, `missing_pages`, `unreadable`. Caseworker only: `year_mismatch` (year box and body sentence disagree), `extra_pages` (multi-document PDF), `check_failed` (our checker crashed: our failure, so the applicant is not warned). | Each code names one problem someone can act on; the applicant is never warned about things they can't fix. | Decided (T2 approved) |
| 27 | Cutoff day boundary | "Before the cutoff" excludes the cutoff day: with June 1, May 31 is the last day that accepts Y−3. | "Until June 1" is ambiguous; this picks one reading. | Decided (T2 approved) |
| 28 | Check order | Stop early with one issue for: a failed check, an unreadable document, or a non-NOA (its year and pages are irrelevant). For an NOA, collect every problem, so the applicant can fix them all in one go. | Avoids confusing lists like "not an NOA, wrong year, missing pages" for a T4. | Decided (T2 approved) |
| 29 | How the application date is assigned | The server sets it automatically when the applicant **creates** (starts) the application. The applicant can never change it; the browser never sends it. **A caseworker can change it.** The exact moment is stored in UTC; the date is read in **Pacific time** (`America/Vancouver`) for every agency. | Tabeen's decision. One time zone keeps it simple; Pacific avoids the UTC evening problem (8 pm on May 31 in Canada is already June 1 in UTC). | Decided |
| 30 | Caseworker changing the application date | Requires a note, like an override, and writes an audit row with the old and new dates. Existing check results are not re-run; required years follow the new date for later checks and for display. | Same accountability as overrides (audit requirement). | Decided (approved Oct 31) |
| 31 | Early-year window in the demo | Not demoed. It stays implemented and tested (default on, June 1), but the demo needs no special dates or settings screen for it. | Tabeen: not the purpose of the demo. | Decided |
| 32 | Overnight work, Oct 31 | Tabeen asked Claude to plan and build everything that doesn't need him while he sleeps. Where an open question blocks work, Claude takes the Build Plan's proposed default, marks it **Proposed** here, and keeps going. Everything Proposed is for review. | Tabeen's instruction. | Decided |

## 2026-10-31 overnight (approved by Tabeen the same day)

Made while Tabeen slept (decision 32), each needed to keep building. Tabeen approved all of them on Oct 31.

| # | Topic | Decision | Why | Status |
| --- | --- | --- | --- | --- |
| 33 | Completeness, refined | Rule 3 of row 15 becomes "the highest "Page N" read is not more than the number of NOA pages received" instead of "no gaps in the numbers found". "Date issued" (only on page 1) also counts as page 1 being present. | OCR misses some "Page N" markers on photos, and photos can arrive out of order; the old rule then saw false gaps. Same intent, more robust. | Decided (approved Oct 31) |
| 34 | Applicant access | A private link per application (the Build Plan's proposal). Only a SHA-256 hash of the token is stored. | So a database leak doesn't hand out working links. Weak compared with accounts (Build Plan finding 20); fine for the demo. | Decided (approved Oct 31) |
| 35 | Full-time student status | The applicant declares it when listing the household; a caseworker can mark it not verified (stored, no screen yet). Declared students 18+ get no NOA slots. | Build Plan's proposal. | Decided (approved Oct 31) |
| 36 | Proof of Income Statement | Not supported for Nov 12 (stretch, as planned). | Time. | Decided (approved Oct 31) |
| 37 | No-NOA path | Not built. The open product question stays open. | Needs Tabeen's client knowledge. | Decided (approved Oct 31) |
| 38 | Application date if a correct NOA never arrives | Holds indefinitely; nothing expires it. | No rule given; easiest to change later. | Decided (approved Oct 31) |
| 39 | React details | TypeScript and Vite; no component kit (hand-written CSS, generic look, no external fonts or CDNs); caseworker sessions in a signed, HTTP-only, SameSite=Lax cookie (8 hours). | Fewest dependencies; nothing loaded from third parties; same-origin cookies need no token handling in the browser. | Decided (approved Oct 31) |
| 40 | Development vs test data | Thresholds and rules were tuned only on the development set (seed 2026). Reported results come from a separate test set (seed 7331) generated after tuning ended. | Tuning and reporting on the same data overstates accuracy. | Decided (approved Oct 31) |
| 41 | One input type per synthetic document | Each generated document is rendered once, as a text PDF, a scan or photos (about a third each), so ~600 items mean ~600 model calls. This changes T7's done-when ("every positive in all three forms"). | Keeps Spark time at the Build Plan's ~600 calls; results are still reported per input type. | Decided (approved Oct 31) |
| 42 | OCR pipeline design | Find and flatten the page (edges first, then brightness); orientation by trying turns and keeping the best read (Tesseract's own orientation detection proved unreliable on photos); straighten remaining tilt; divide out uneven lighting before OCR; sharpness and brightness measured on the original. Thresholds: sharpness 10, brightness 120, confidence 40 (tuned on dev; see ocr.py). | Each step fixed a failure measured on the dev set (photo false rejections 41/86 → 1/86). | Decided (approved Oct 31) |
| 43 | Fast tier in the app | The rules pipeline (text layer, else OCR). A vision model can be switched on with `FAST_BACKEND=vlm:<model>`, and a background check with `THOROUGH_BACKEND=vlm:<model>`. | The rules pipeline runs in about a second and is the baseline every model must beat (Build Plan). | Decided (approved Oct 31) |
| 44 | Demo agency names | "Northbrook Housing Office" (ON) and "Prairie Gate Housing Services" (AB), invented. | Guardrail 6. Not trademark-checked. | Decided (approved Oct 31) |
| 45 | RVL-CDIP | Not downloaded overnight; easy negatives are generated locally for now. | The license call is Tabeen's (decision 24). | Decided (approved Oct 31) |
| 46 | Warning wording | Drafts in `src/lintel/app/messages.py`, one per issue, from the spec's generic text. | Decision 11: Claude drafts, Tabeen edits. | Decided (approved Oct 31) |
| 47 | A model for debugging | `qwen2.5vl:7b` pulled on the Mac (the Build Plan's named baseline for debugging). Nothing else downloaded. | The shortlist needs approval first. | Decided (approved Oct 31) |

## 2026-10-31 afternoon: model comparison

| # | Topic | Decision | Why | Status |
| --- | --- | --- | --- | --- |
| 48 | Model shortlist (T9) | Approved. The small tier is compared on the Mac first: `qwen3-vl:8b` and `gemma4:12b` against the `qwen2.5vl:7b` baseline, each tested separately on the same 600 test items. | Tabeen: test both separately and see which does better. | Decided |
| 49 | Exact model tags | Instruction-tuned versions at Q4_K_M, named in full: `qwen3-vl:8b-instruct`, `gemma4:12b-it-q4_K_M`; on the Spark `qwen3-vl:32b-instruct`, `gemma4:31b-it-q4_K_M`. | Ollama's plain `qwen3-vl:8b` and `:32b` tags are the Thinking versions, and `gemma4:12b`'s default tag doesn't state its quantization. Same quantization as the 7B baseline. | Decided (follows 48 and 50) |
| 50 | Thinking mode | Off for every model (`think: false` in each request). | Fair comparison and a fast check; a model that reasons first could run out of output tokens before writing the JSON. | Decided |
| 51 | How the better model is picked | Agreed before running, in this order: (1) fewer false rejections, (2) fewer misses, (3) the housing-office letters (hard negatives) labelled correctly, (4) fewer tax-year errors on readable documents, (5) p95 latency, where over 10 s rules a model out of the fast check. A difference of one or two errors on ~300 items counts as a tie. | So the results pick the model, not us after seeing them. | Decided |
| 52 | Ollama version | Upgraded with Homebrew from 0.33.0 to 0.40.13; all three small models rerun on it. Every model gets the same page-1 image (longest side 1280 px). The 0.33.0 results are kept in `eval_results/ollama-0.33/`. | Ollama 0.33.0 gave Gemma 4 a fixed ~268 image tokens per page (its lowest useful budget); 0.34.1+ picks the budget from the image size (measured: 569 tokens for our page, against 1,242 for Qwen3-VL and 1,612 for Qwen2.5-VL). Tabeen chose to upgrade and rerun all three. | Decided |
| 53 | Tie-break by model origin | If Qwen and Gemma tie on rule 51, the non-Chinese model (Gemma, from Google) is chosen. Applies in both tiers. | Procurement (Build Plan finding 16): a housing agency is more likely to accept a non-Chinese model. Tabeen's call. | Decided |

### Note on the portal name (row 8)

A quick web search on 2026-10-31 (not a trademark search) found:

- "Easy Tenant": a Cushman & Wakefield Brazil real-estate tool, an "EasyTenant" iPhone app for apartment residents, and an "Easy Tenants" property-management app. Tenant.ca also uses the tagline "Tenancy Made Easy".
- "DoorReady": no exact match, but too close to DoorLoop (property-management software with an affordable-housing product) and RentalReady.
- "Hearthpath": no exact match; nearby names are Hearth (home-improvement contractor software) and HomePath (a mortgage app).
- "Lintel": no housing-software match; the closest is Lintelic, a project-tracking tool.
