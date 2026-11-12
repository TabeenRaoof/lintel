# Presentation outline: Nov 12 (draft for Tabeen to edit)

**For Nov 12, use [presentation-3min.md](presentation-3min.md)** (decision 80): the slot is 3 minutes. This longer version is kept for a longer talk.

Audience: hackathon judges and attendees, technical but not housing experts. About 8–10 minutes: talk, live demo, numbers.

## 1. The problem (1 min)

- Social-housing applicants upload their CRA Notice of Assessment to prove income. Some upload a blank page, a T4, last year's notice, or page 1 only, just to get past the step.
- A caseworker finds out days or weeks later; each bad document costs about 30 minutes of follow-up, and the applicant's decision is delayed. It happens weekly (Tabeen's years as a Technical Account Manager for agencies in ON, AB, SK and BC; two agencies confirmed they want this).
- Not fraud detection: just "is this the right document, for the right year, complete, readable?"

## 2. The approach (1.5 min)

- **Check at upload, in about a second; warn, don't block.** A wrongly warned applicant on a mandatory step is the costliest error, so the false-rejection rate is the primary metric, and the caseworker always has the last word (override with a note, all audited).
- **Cheapest reliable method first.** NOAs downloaded from CRA My Account are text PDFs: read the text directly (7 ms). Scans and phone photos: find the page, fix rotation, even out lighting, OCR, the same rules. A vision model only where it beats the rules.
- **Privacy by design.** Self-hosted models only (Ollama), no third-party AI APIs; synthetic data stamped SPECIMEN; real NOAs never touch the code, the repo or the shared Spark.
- One diagram: upload → text layer or OCR → rules → (vision model) → one function decides issues → applicant message / caseworker detail.

## 3. Live demo (3 min)

Use the demo pack: eight named synthetic files, each checked in advance (`python -m lintel.generator.demo`, runbook section 5).

1. Applicant starts an application (two adults, one full-time student: the student gets no NOA slots). The application date is set by the server and kept even if documents change later.
2. Upload a clean text-PDF NOA: "Looks good, tax year 2024".
3. Upload a wrong-year NOA: the warning names the year found and the year needed.
4. Upload a T4: "this looks like a T4 slip".
5. Upload two phone photos of an NOA, one sideways: passes.
6. Upload everything at once (the photo demo pack's `batch/`: 11 photos and two PDFs), by dragging the files onto the box (decision 79). The table sorts the pages into documents and proposes a slot for each. The Proof of Income Statement (G02) goes to its own optional slot: "Ontario also takes a Proof of Income Statement; it's recognised and filed, and a caseworker looks at it" (decision 78). The invoice (G01) is tagged "Not recognised" and set to "Don't use". Say: "An invoice, picked up with everything else in the folder. We can't tell what it is, so it's left out, and when you finish it's deleted, with no copy kept. If it were your ID, you'd choose "ID or status document" yourself: we don't guess at IDs." (Decisions 75 and 78; the generator never makes IDs.) Then D01, tagged "Duplicate": "the same photo chosen twice, under another name. We compare the pages, not the names." (Decision 77.)
7. Caseworker signs in: the queue (oldest first), the application, each adult's checklist, the flagged T4, an override with a note, the audit log.

## 4. The numbers (2 min)

On a held-out synthetic test set (600 uploads; thresholds tuned on a separate development set):

| | Rules pipeline | Target |
| --- | --- | --- |
| False rejections | 1/283 (upper bound 1.7%) | under 2% |
| Misses | 0/317 (upper bound 0.9%) | under 2% |
| Tax year on readable documents | 350/350 | 99% |
| 95th-percentile latency | 1.7 s (text PDFs 10 ms) | 5–10 s |

- Talk about the upper bound: 0 errors in 150 items still means "up to 2%". That's why the targets need hundreds of test items, and why the 10–20 real photos are reported as counts, not percentages.
- Three small vision models on the Mac, each run on all 600 items, the winner picked by a rule agreed before the runs: **Gemma 4 12B**. Tied with Qwen3-VL on errors, the only one not fooled by the housing-office letter, and the fastest (6.4 s p95).
- The two Qwen models called every housing-office letter asking for an NOA an NOA, with their own confidence at 0.98–1.0. A strong slide: "the model was certain, and wrong; that's why model confidence never drives a decision here."
- No model beat the rules on false rejections, so the fast check stays the rules (0.6 s, 1.7 s p95). Gemma's gain is the message: it names a photo of something else as "not an NOA".
- **Real camera** (synthetic documents, printed and photographed): the rules wrongly warned 7 of 11 real NOA photos, against 1 of 78 synthetic ones; Gemma 3 of 11. "Our fake photos were too easy" is a strong honest slide. *(Update with batch 2 after the fixes.)*
- Large model from the Spark: *(fill in)*. The two-tier design survives only if the large model beats the small one on hard negatives, and Gemma 12B leaves little to beat on the synthetic ones (97 of 98 named correctly, no misses).
- Real held-out set: *(fill in counts from runbook section 4)*.

## 5. Honest limits and what's next (1 min)

- Synthetic data, designed by the same team as the rules: real photos are the real test.
- Real portals use applicant accounts, not private links; production would run in a Canadian cloud region.
- Next: checking the Proof of Income Statement like an NOA (today it's filed, not checked), French NOAs, annual reviews (the real volume driver), agency settings screen.

## 6. DGX Spark (30 s)

- Students get the Spark's chat and API only (decision 70), so its role is the office's shared model server on site, measured in session 2 (Nov 4): pages per minute as requests pile up, against the Mac's best.
- Two drafted versions of the slide, "it scales" and "it doesn't scale", with the rule that picks one: [spark-slide.md](spark-slide.md). Filled in from session 2's numbers.
