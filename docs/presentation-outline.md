# Presentation outline: Nov 12 (draft for Tabeen to edit)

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

Use synthetic files from `data/test/files/` (runbook section 5).

1. Applicant starts an application (two adults, one full-time student: the student gets no NOA slots). The application date is set by the server and kept even if documents change later.
2. Upload a clean text-PDF NOA: "Looks good, tax year 2024".
3. Upload a wrong-year NOA: the warning names the year found and the year needed.
4. Upload a T4: "this looks like a T4 slip".
5. Upload two phone photos of an NOA, one sideways: passes.
6. Caseworker signs in: the queue (oldest first), the application, each adult's checklist, the flagged T4, an override with a note, the audit log.

## 4. The numbers (2 min)

On a held-out synthetic test set (600 uploads; thresholds tuned on a separate development set):

| | Rules pipeline | Target |
| --- | --- | --- |
| False rejections | 1/283 (upper bound 1.7%) | under 2% |
| Misses | 0/317 (upper bound 0.9%) | under 2% |
| Tax year on readable documents | 350/350 | 99% |
| 95th-percentile latency | 1.7 s (text PDFs 10 ms) | 5–10 s |

- Talk about the upper bound: 0 errors in 150 items still means "up to 2%". That's why the targets need hundreds of test items, and why the 10–20 real photos are reported as counts, not percentages.
- Vision model on the Mac (qwen2.5vl:7b): the same outcome as the rules on all 600 items, 4–5 times slower (8.0 s p95), and it called every housing-office letter asking for an NOA an NOA, with its own confidence at 1.0. A strong slide: "the model was certain, and wrong; that's why model confidence never drives a decision here." Large model from the Spark: *(fill in)*. The two-tier design survives only if the large model beats the small one on hard negatives.
- Real held-out set: *(fill in counts from runbook section 4)*.

## 5. Honest limits and what's next (1 min)

- Synthetic data, designed by the same team as the rules: real photos are the real test.
- Real portals use applicant accounts, not private links; production would run in a Canadian cloud region.
- Next: Proof of Income Statement (Ontario accepts it), French NOAs, annual reviews (the real volume driver), agency settings screen.

## 6. DGX Spark (30 s)

- What ran on the Spark: the large-model evaluation on ~600 synthetic images, resumable across one-hour slots.
- What was measured: seconds per image, parallel throughput, 32B vs the alternative. *(fill in)*
