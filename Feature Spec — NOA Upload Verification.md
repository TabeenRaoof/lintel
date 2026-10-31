# Feature Spec — NOA Upload Verification

Oct 27, 2026 · @Tabeen Raoof

## How to use this skeleton

Bracketed prompts are for the author to answer in his own words. Lines marked **Decided** record choices already confirmed. Lines marked **Proposed** need a yes or no. Delete this section before sharing.

## Summary

This feature builds on the existing workflow for applicants that upload tax documents - NOA. A Vision model will review the NOA and make sure the document represents a valid NOA document and not a picture of something else just for the applicant to move forward in the application process. The purpose of this feature is not to detect fraud or forged documents, it's just to make sure that it's an NOA document.

## Problem

Housing agencies receive a blank page or a photo of something else other than an NOA document uploaded by an applicant to bypass the step in the application. The cost for the agency is the time of an employee following up with the applicant to get them to provide proper documentation (appx. 30 min of employee time for each false document)

- What applicants upload today when asked for an NOA, and what goes wrong: wrong document, wrong year, one page only, document is unreadable (low quality), unreadable photo.
- How and when caseworkers discover the problem: usually when reviewing the application but also sometimes they may miss it and come up later when another person does a final review. At times, it could even be missed and caught when they are being moved to the house or not caught at all.
- What it costs the caseworker: follow-up calls or emails, re-review, re-opening files. The final result could be rejecting the application and also spending hours extra in some edge cases. But in general, I expect one employee spending an average of 30 minutes more on each application that has an issue with the NOA document.
- What it costs the applicant: delays to eligibility or a rent-subsidy decision.
- I would see cases like this on weekly basis

## Evidence

**Decided:** two client agencies confirmed that this would be a good feature when asked. Clients are described by type and province only, not by name.

| Client (anonymized) | Type and province | What they said or confirmed |
| --- | --- | --- |
| Agency A | municipal housing office, Ontario | It would be great if the system rejects documents that are not NOA |
| Agency B | municipal housing office, Alberta | Flagging false documents when they are not NOA is very helpful |

- &#91;How many of your \~20 clients required an NOA upload? Your estimate.\]
- &#91;Was this ever raised as a formal feature request, or only when you asked? Say which, honestly.\]

## Users and goals

| User | Goal | What they see |
| --- | --- | --- |
| Applicant (each adult in the household) | Submit the right documents once, without a callback | Upload slots per adult, an instant check, a plain-language warning if something looks wrong |
| Caseworker | Review complete, correct files faster | A queue of applications, a checklist per adult, each verdict with its reasons |
| Agency admin | Match the check to the agency's own policy | Settings for valid documents, the year rule, and warn versus block |

&#91;Add anything the table misses from your client experience, e.g. applicants with limited English or only a phone.\]

## Scope

**In scope (Decided):**

- Notice of Assessment, with a Notice of Reassessment treated as the same document class
- Two NOAs per adult in the household
- Four checks: document type, tax year, completeness, readability
- Applicant upload flow with an instant check
- Caseworker queue with a checklist per adult, overrides and an audit log
- Per-agency settings
- Simple caseworker login; each caseworker sees only their own agency
- English-language documents

**Out of scope:**

- Fraud or tampering detection
- Matching the name on the document to the applicant
- Extracting income figures such as net income
- Proof of Income Statement ("Option C print"): stretch goal
- French-language NOAs and Revenu Québec notices
- Any other document type (pay stubs, IDs, bank statements)

Fraud detection is out of scope because it requires more time to train models for this and the scope is deliberately kept for the limitations of the hackathon.

## Requirements

1. **Applicant upload flow**
   1. Each adult in the household has two NOA slots, one per required tax year.
   2. A photo or PDF upload gets an instant check within \[5-10\] seconds.
   3. If a check fails, the applicant sees a plain-language warning naming the problem. Warning wording: "Please upload your Notice of Assessment or Notice of Reassessment for tax year \[required year\]. Make sure the scan is clear and captures the whole document"
   4. **Decided:** by default the applicant can upload anyway; the document is then flagged for the caseworker. Whether an agency can switch this to block is an agency setting.
2. **Checks on each document**
   1. Type: is it an NOA or a Notice of Reassessment?
   2. Tax year: which year does it cover, and is that a required year? See Business rules.
   3. Completeness: are all pages present? Typically 2 pages but we don't want to be too strict here
   4. Readability: is the image clear enough to read? If not, ask for a re-take.
3. **Thorough check in the background**
   1. A second, slower check runs after upload. Its result goes to the caseworker, not the applicant.
   2. Should a disagreement between the fast and thorough checks be shown to the caseworker? yes, as a flag.
4. **Caseworker review**
   1. A queue of applications, sorted by oldest first. The application date is preserved (see Business rules).
   2. Per adult: the two NOA slots, each with its verdict, detected tax year, reasons and confidence.
   3. The caseworker can accept or override any verdict, with a required note.
   4. Every verdict and override is recorded in an audit log: who, when, what changed.
5. **Agency settings**
   1. Which document classes are valid.
   2. The tax-year rule, including the early-year window if adopted.
   3. Warn or block when a check fails.
6. **Access**
   1. **Decided:** a simple caseworker login, with passwords stored hashed.
   2. A caseworker sees only their own agency's applications.
   3. &#91;How does an applicant get back to their application? Proposed: a private link per application.\]

## Business rules

- **Decided, year rule:** for an application in year Y, the required NOAs are for tax years Y−1 and Y−2. In 2026 that means 2024 and 2025.
- **Proposed, early-year window:** until an agency-set cutoff date (e.g. June 1), tax years Y−2 and Y−3 are also accepted, because the Y−1 NOA may not be issued yet.
- **Decided, reassessments:** if both an NOA and a Notice of Reassessment exist for the same year, the reassessment is the current version and the pair is flagged for the caseworker.
- **Proposed, duplicates:** one document per required year per adult; a second upload for the same year replaces the first, and the replacement is logged.
- **Decided, who provides NOAs:** every member 18+ who is not a full-time student.
- **Decided, application date:** the applicant should still keep the application date that they originally applied even if their NOA document is not correct. Meaning, if they apply on July 1 and had their document flagged, but then they uploaded their correct NOA document on July 20, they should keep the July 1 as their application date once they are in the queue for housing.

## Edge cases

| Case | Expected behavior | Status |
| --- | --- | --- |
| Valid NOA, wrong year | Warn: names the year found and the years required | Decided |
| Page 1 only of a multi-page NOA | Warn: asks for all pages | Decided |
| Blurry or dark phone photo | Warn: asks for a re-take with tips | Decided |
| Other CRA document (T4 slip, T1 return, GST/HST or CCB notice) | Warn: not an NOA, says which document it looks like | Decided |
| NOA and Notice of Reassessment for the same year | Accept both; reassessment is current; flag the pair | Decided |
| Applicant applies before the Y−1 NOA is issued | Depends on the early-year window | Open: cutoff date pending |
| Real NOA wrongly flagged by the check | Applicant uploads anyway; caseworker overrides; logged | Decided |
| Multi-document PDF (NOA plus other pages) | The system should accept and add a note for the caseworker on which pages are NOA | Decided |
| Image rotated or sideways | Correct the rotation before checking | Decided |

## Non-functional requirements

| Area | Requirement | Status |
| --- | --- | --- |
| Latency | Instant check returns within \[TBD\] seconds at the 95th percentile (I proposed 5-10 seconds above but this can change) | Open: set after the first benchmark |
| Privacy | The model is self-hosted; applicant documents are never sent to a third-party AI provider | Decided |
| Data residency | Runs in a Canadian cloud region, matching how Canadian client data is hosted today | Decided |
| Isolation | A caseworker can never see another agency's applications | Decided |
| Audit | Every verdict, override and replacement is logged with who and when | Decided |
| Retention | 7 years | Decided |
| Demo data | Synthetic documents only, stamped SPECIMEN; real NOAs used only locally for testing | Decided |

## Success metrics

The metric that matters most is the false-rejection rate, because a wrongly warned applicant on a mandatory step is the costliest error.

| Metric | Definition | Target |
| --- | --- | --- |
| False-rejection rate | Real NOAs that get a warning | under 2% |
| Miss rate | Non-NOAs or wrong-year NOAs that pass with no warning | under 2% |
| Tax-year accuracy | Detected year matches the true year | 99% or higher |
| Instant-check latency | 95th-percentile time from upload to verdict | \[TBD seconds\] |

Caseworker time saved cannot be measured without real users. State it as the hypothesis the feature tests, not a result.

## Evaluation plan

Three approaches are compared on the same test sets; synthetic and real results are always reported separately.

| Test set | Source | Purpose |
| --- | --- | --- |
| Synthetic positives | Generated NOAs with fake data, stamped SPECIMEN, rendered as PDFs and phone-style photos | Volume and year coverage |
| Hard negatives | Other CRA documents (T4, T1, benefit notices), wrong-year NOAs, single pages | The errors that matter |
| Easy negatives | RVL-CDIP document images, also stamped | Unrelated documents |
| Real held-out set | Own and spouse's NOAs plus household documents, photographed in varied conditions, kept on the local machine only | Honest check of the synthetic-to-real gap |

**Approaches compared:**

1. Rules baseline: text recognition plus rules ("Notice of Assessment" and a tax year present)
2. Small vision model, fast enough for the instant check (runs on a 32 GB Mac)
3. Large vision model (32B or 72B) on the DGX Spark, as the thorough check

&#91;Write one sentence on the bar each approach must clear: e.g. a model is only used where it beats the rules baseline on false rejections.\]

## Review notes (Oct 28)

A technical and business review of this spec found the items below; the full findings table is in the Build Plan. Proposed items need a decision, Verify items need checking.

| Item | Note | Status |
| --- | --- | --- |
| Text-layer PDFs | NOAs downloaded from CRA My Account are probably text PDFs; a text-extraction check needs no OCR or model and runs first | Verify on your own NOA |
| Multi-file slots | Phone photos arrive one image per page, so each NOA slot accepts several files (Requirement 1.1) | Decided in Build Plan |
| Latency | Measured from file received to verdict, excluding upload time | Clarification |
| Completeness | Proposed rule: the page showing line 23600 (net income) must be present; Ontario's O. Reg. 316/19 verifies income from that line | Proposed; check AB, SK, BC |
| Proof of Income Statement | Ontario regulation accepts it as an NOA equivalent, so the product must support it; stays stretch for the hackathon | Verified (Ontario) |
| No-NOA path | Ontario directives allow approximated income at first-year move-in, which conflicts with "upload is compulsory" | Verify against client experience |
| Annual reviews | RGI is reviewed every 12 months with fresh NOAs; annual reviews are the real volume | Business note |
| Confidence | A model's self-reported confidence is uncalibrated; caseworkers see agreement between checks instead (Requirement 4.2) | Decided in Build Plan |
| Vision model scope | The model reads page 1 only; completeness and readability are computed from page text and image sharpness | Decided in Build Plan |
| Official marks | Synthetic NOAs must not carry the Government of Canada or CRA logo and wordmark | Likely; not legal advice |
| Fairness | Worse phones mean more "unreadable" warnings; warn-don't-block mitigates, and results are reported by input type | Design note |
| Warning vs Agency A | Agency A asked for rejection; the spec warns by default because a false rejection on a mandatory step costs the applicant most, and agencies can switch to block | Add one sentence to Requirement 1.4 |

## DGX Spark compute plan

Estimate: 5–8 one-hour sessions to evaluate both the 32B and 72B models, or 3–5 if only one is kept after the first benchmark.

The Spark runs only the large-model check. Real NOAs never go on it (shared machine), so the large model is evaluated on the synthetic set only, about 600 images.

**Per-image time, estimated from first principles.** Text generation is limited by memory bandwidth (273 GB/s): the 72B (49 GB) tops out near 5 tokens/s, the 32B (21 GB) near 13 tokens/s. Reading the image is compute-bound and should take a few seconds. With a compact JSON answer of about 30 tokens: 72B ≈ 10–25 s per image, 32B ≈ 4–10 s.

| Task | 72B | 32B |
| --- | --- | --- |
| Setup: install, download models, 20-image benchmark | 1–2 sessions, shared | 1–2 sessions, shared |
| One full run of \~600 images | \~1.7–4.2 h | \~0.7–1.7 h |
| One rerun after a prompt fix | same again | same again |
| Buffer for crashes and lost slots | 1 session | 1 session |

**Tactics to cut sessions:**

1. Debug everything on the Mac first with the same script, the same Ollama API and the 7B model.
2. Write results row by row with resume on restart, so a slot ending mid-run loses nothing.
3. Decide after session 1: if 32B is close to 72B on the 20-image benchmark, drop 72B.
4. Test parallel requests in session 1; batching may raise throughput substantially.

**Ask the organizers:**

- [ ] Do downloaded models persist between sessions? If not, add \~30 min per session.
- [ ] Can slots be booked back to back?
- [ ] Can a job keep running past the end of a slot?

## Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Synthetic data looks unlike real phone photos, so accuracy is overstated | Report the real held-out set separately; augment with skew, blur, shadows and crops |
| The model learns the SPECIMEN stamp instead of the document | Stamp every class, positives and negatives, in the same position |
| Synthetic NOAs could be misused as fakes | Keep the generated set private; publish no generator that outputs unstamped documents |
| The large model is too slow for the instant check | Two tiers: fast check at upload, large model in the background |
| Limited DGX Spark time (one-hour slots) | Benchmark about 20 items per model in the first slot, then size the runs |
| A false warning blocks a legitimate applicant | Warn by default; caseworker override; track the false-rejection rate as the primary metric |
| \[Add any risk from your client experience\] | \[Mitigation\] |

## Open questions

- [ ] Early-year window: adopt it, and with what default cutoff date?
- [x] Which adults must provide NOAs (your clients' actual rule)?
- [ ] Exact wording of the applicant warning messages: one generic message, or one per failure type?
- [ ] Minimum pages that count as a complete NOA. Proposed: the page showing line 23600 must be present
- [ ] Instant-check latency target, set after the first benchmark (measured from file received)
- [x] Document and result retention period
- [x] Caseworker queue sort order
- [x] Multi-document PDFs: split, reject or flag?
- [ ] How an applicant gets back to their application (Requirement 6.3)
- [ ] A fictional name for the portal
- [ ] Is a Proof of Income Statement accepted by your clients?
- [ ] Was there a path for applicants without an NOA (first-year move-in)?
- [ ] Confirm the completeness rule for Alberta, Saskatchewan and BC agencies
