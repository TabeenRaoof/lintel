# The DGX Spark slide: two drafts (Nov 12)

Two versions, written before session 2's numbers exist, so the numbers pick the slide and not the other way round. Square brackets are filled in from session 2 (`results/load-gemma3_4b-*.json`, `results/notes.txt`). Mac numbers are already measured (results.md, "Speed with several users on the Mac").

## Which version (proposed rule, for Tabeen to approve before the numbers come in)

- **Version A, "it scales":** the Spark's pages per minute with 16 requests at once (the lower of its two rounds) is at least **twice** its own rate one at a time (the higher of its two rounds).
- **Version B, "it doesn't scale":** anything less.

Either version also states how the Spark compares with the Mac's best (28–30 pages a minute), because "faster per page" and "more pages as users pile up" are different claims.

## What goes on the slide in both versions

- **Chart:** pages per minute (y) against requests at once (x: 1, 4, 8, 16). Two lines, each with its range over the two rounds as a band: the Spark, and the Mac at its best setting (4 at a time). One annotation: the wait per page at 16 at once on each machine.
- **Footer (small):** gemma3:4b, the Spark's only image model, the same file on both machines (digest [matches / differs]). Every request sets a 4,096-token context. A different page for every request, each level measured twice. Synthetic pages stamped SPECIMEN only; no real NOA ever went to the Spark.

---

## Version A: "One machine for the whole office"

**Title:** One machine for the whole office

**Line under the title:** With 16 caseworkers checking documents at once, the Spark answered [S16] pages a minute, [x16]× its rate for one. The Mac tops out at 28–30.

- **16 at once:** each page waits [W16] s on the Spark, about 35 s on the Mac.
- **Sustained:** round 2 ran at [R2]% of round 1 (the Mac: −9% at its best setting).
- **On site:** the model runs on the office's own machine, so documents never go to a cloud service.

**Say:** "A laptop answers one person at a time; more users just means a longer line. The Spark keeps the line short for a whole office, and the data stays on site."

**Honest limits, said aloud:** shared with other students during the run, so the numbers are a floor; the server answered [P] requests at a time (organizer's setting); one model, the small one installed.

---

## Version B: "Faster per page, but the line still forms"

**Title:** What the Spark does, and what limits it

**Line under the title:** One page at a time, the Spark answered [S1] pages a minute against the Mac's 22–26. With 16 at once it stayed at [S16]: the server works on [P] requests at a time.

- **Per page:** [faster / about the same / slower] than the Mac ([T1] s against 2.4–2.7 s one at a time).
- **16 at once:** each page waits [W16] s on the Spark, about 35 s on the Mac.
- **Sustained:** round 2 ran at [R2]% of round 1 (the Mac: −9%).
- **Why it doesn't scale here:** how many requests run at once is a server setting the organizer controls ([P], their answer), not something a student request can change. A setting with more at once wasn't measured, so no claim is made about it.

**Say:** "The hardware has room to spare: 121 GB of memory, and the model needs about 4 GB. What limits it here is the shared server's setting. We measured that rather than assume the slide we wanted."

**Honest limits, said aloud:** shared machine; one small model; students get the API only, so nothing could be tuned or installed.

---

## Optional line, either version (only if A3 ran)

**Second opinion, on site:** a 32B text model read the pages the small model called notices. It flagged [F7] of the [7] look-alikes that got through, and [Fn] of [n] real notices, for a caseworker. A second opinion only ever adds a caseworker flag, never a warning for the applicant (warn, don't block).

## Fill-in table (after session 2)

| Placeholder | Meaning | Where it comes from |
| --- | --- | --- |
| [S1], [S16] | Spark pages per minute, 1 and 16 at once (range over the two rounds) | `ranges` in the load JSON |
| [x16] | [S16] (lower round) ÷ [S1] (higher round) | computed |
| [T1] | Spark median seconds per page, one at a time | `ranges` |
| [W16] | Spark median wait per page, 16 at once | `ranges` |
| [R2] | Round 2 against round 1, every level together | `by_round` |
| [P] | Requests the Spark's Ollama works on at once | organizer's answer, `results/notes.txt` |
| digest | Same gemma3:4b file as the Mac (`68ceab7e468a…`) | `digest` in the load JSON |
| [F7], [7], [Fn], [n] | Second-opinion flags on look-alikes and real notices | `score.py --second` |
