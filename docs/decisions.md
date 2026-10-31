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
| 14 | **The text layer puts labels and values apart.** Extracted text reads "Tax year / Date issued / 2024 / Mar 13, 2025", not "Tax year 2024". On page 2 it reads "Social insurance number / Tax year / XXX XXX XXX / 2024". Taking "the line after the label" would return the wrong field. | Year extraction uses word positions: find the "Tax year" label, then take the year on the same row to its right. Cross-check against the body sentence "We assessed your 2024 income tax and benefit return". Disagreement becomes an issue, not a guess. | Likely. Verify with the PDF library on the sample. |
| 15 | **Completeness rule (proposed).** Each page has a "Page N" marker but no "of M" total, and line 23600 is on page 2. Rule: page 1 is present, line 23600 appears on some page, and the page numbers found have no gaps. A missing trailing page can't be detected, but agencies need line 23600, not the extra pages. | Completeness check in the rules. Matches "don't be too strict" in the spec. | Proposed |
| 16 | **Form code.** Page 1 ends with "T451 E (19)X": T451 is the NOA form number and "E" means English. | Extra signal for the document-type rule, never the only one. Unknown whether a Notice of Reassessment uses the same code. | Likely |
| 17 | **Every page repeats "Notice details" with the tax year.** | Each page can be tagged with its year. This finds the NOA pages in a multi-document PDF and flags an upload that mixes pages from different years. | Likely |
| 18 | **Official marks.** The sample carries the CRA signature, the Canada wordmark and a "Commissioner of Revenue" signature. | The generator copies the layout, labels and fonts, but replaces the header and wordmark with a placeholder (guardrail 9). | Decided |

### Note on the portal name (row 8)

A quick web search on 2026-10-31 (not a trademark search) found:

- "Easy Tenant": a Cushman & Wakefield Brazil real-estate tool, an "EasyTenant" iPhone app for apartment residents, and an "Easy Tenants" property-management app. Tenant.ca also uses the tagline "Tenancy Made Easy".
- "DoorReady": no exact match, but too close to DoorLoop (property-management software with an affordable-housing product) and RentalReady.
- "Hearthpath": no exact match; nearby names are Hearth (home-improvement contractor software) and HomePath (a mortgage app).
- "Lintel": no housing-software match; the closest is Lintelic, a project-tracking tool.
