# The 3-minute talk (proposal, Nov 11, for Tabeen to edit)

**Status:** a proposal. [presentation-outline.md](presentation-outline.md) (the 8–10 minute version) stays as it is until Tabeen approves this one.

**Constraint:** 3 minutes is the whole slot, in person or as a submitted video (organizer, Nov 10). No live demo: the 49 s clip from the Spark plays instead.

**Order:** Tabeen's plan, with parts 3 and 4 merged into one slide, since "on site, private, no fees" and "why the Spark" are one argument. About 140 words a minute.

| Part | Time | Words |
| --- | --- | --- |
| 1. The problem, both sides | 0:00–0:35 | 87 |
| 2. What Lintel does | 0:35–0:50 | 40 |
| 3. On the Spark, and how it works | 0:50–1:55 | 134 |
| 4. The demo clip, narrated | 1:55–2:45 | 99, over 49 s |
| 5. Close | 2:45–3:00 | 18 |

378 words in all: about 2 minutes 40 seconds at an even pace, leaving about 20 seconds for pauses.

Rehearse to start the clip by 1:55 at the latest. If you run long in person, the end of the clip (the caseworker side) is what gets cut.

**Option:** to move the demo third (problem, what it does, demo, then the Spark), swap parts 3 and 4 and open part 3 with "Everything you just saw ran on the Spark." Recommended in person: if time runs out, the Spark slide can be shortened, but the clip can't. For a submitted video, either order works, because the timing is fixed when it's edited.

---

## 1. The problem, both sides (0:00–0:35)

**Slide:** two columns.
- *The housing office:* applications missing documents, or with documents in the wrong place → follow-ups and delays.
- *The applicant:* many documents, many upload boxes. Confusing, especially for older applicants.

**Say:** "For years I've supported housing providers in Ontario, Alberta, Saskatchewan and BC. They all have the same problem. Applications arrive missing documents, or with documents in the wrong place: a tax notice uploaded as the ID, the ID uploaded as the tax notice. Each one means a follow-up from a caseworker the office can't spare, and a delay for the family. For the applicant, it's a wall of upload boxes, and it's confusing, especially for older applicants. Two of those providers told me they want this fixed."

*Tabeen's call:* whether to name the company. The project avoids real vendor names, and naming it on stage could suggest the company is involved. Your employer may also have a rule about it.

## 2. What Lintel does (0:35–0:50)

**Slide:** "Drop everything in one box → each document sorted to its place, checked, and anything unknown set aside."

**Say:** "With Lintel, the applicant drops all their files in one place. A model running on the office's own machine reads every page. It puts each tax document where it belongs and sets aside anything it can't name, instead of guessing."

## 3. On the Spark, and how it works (0:50–1:55)

**Slide:** the pipeline as one line: upload → the text, or OCR on a photo → plain rules **and** a small vision model (Gemma 3 4B) read every page → sorted into the application's slots → the caseworker has the last word. Under it, three points:
- On site: no document leaves the building.
- No fee per document.
- Room for a bigger model: a 32B second opinion flagged **20 of 20** look-alikes the 4B model let through, and doubted **10 of 367** real notices.

Footer: synthetic test documents stamped SPECIMEN; no real tax document was used.

**Say:** "If I ran a housing office, this box would sit in the building. Tax documents are as sensitive as it gets: here nothing goes to a cloud service, and there's no fee per document.

Each page is read twice: by plain rules on its text, and by a small vision model, Gemma 3 4B, on its image. On the photos I tuned it on, the rules alone sorted 6 of 16 documents right, the model 13, and the two together all 16.

The Spark has the memory for much more. I tested a 32-billion-parameter model on it as a second opinion. It caught all 20 look-alikes the small model had let through, including 11 letters asking for a tax notice. It doubted only 10 of 367 real notices, all photos with little readable text."

*Wording kept on purpose:*
- No speed claim. The clip's own label says the sort took about 28 s on the Spark; the Mac took 15 s (one run each).
- "Tested", not "Lintel does": the second opinion isn't in the app yet.
- "On the photos I tuned it on": 6, 13 and 16 of 16 are development-set numbers.

## 4. The demo clip (1:55–2:45)

Narration by what's on screen (time it against the clip; the sort plays 8× faster).

| On screen | Say |
| --- | --- |
| The landing page, the form, "Your application" | "An applicant starts an application. No account, just a private link." |
| Dragging the 13 files, Sort | "They drag in everything at once: tax notices, photos of pages, a T4, a letter, an invoice. Sorting took about 28 seconds on the Spark; it's sped up here." |
| The table, "Add 3 documents" | "Each notice goes to its year, and the Proof of Income Statement to its own place. The T4 and the letter aren't needed. The invoice isn't recognised, so it's left out and deleted. A photo chosen twice is caught. One click adds the three that belong." |
| The caseworker: queue, application, Slot A, Proof of Income, audit log | "The caseworker sees each slot's check, and every step in the audit log." |

*Be ready for one question:* the clip shows Slot A "Flagged" with "Pages missing", on a notice that's complete. That's the known weakness of the upload check on photos (OCR reads too little of a photo), the same one the rules showed on real camera photos. If asked: "the check warns, a person decides, and that photo warning is the next fix."

## 5. Close (2:45–3:00)

**Slide:** Lintel. Fewer follow-ups for the office, one box for the applicant, nothing leaves the building. Name, contact.

**Say:** "Fewer follow-ups for the office, one box for the applicant, and no document leaves the building. Thank you."

---

## If it's a submitted file

The whole 3 minutes has to be one video. Keynote and PowerPoint can both record narration over a slideshow, with the clip on its own slide, and export it as a movie. Use the 49 s clip `Lintel demo on Spark 2026-11-10.mp4` (the private link is blurred). The other versions show the private link, and none of them goes in the repo.

## Numbers used, and where they come from

| Claim | Source |
| --- | --- |
| 20 of 20 look-alikes flagged; 10 of 367 real notices doubted; 11 housing-office letters | results.md, "The Spark, session 3", A3 (recounted from the generator's labels) |
| 6, 13, 16 of 16 documents sorted right (development set) | results.md, "Batch sorting on photos" |
| About 28 s on the Spark, 15 s on the Mac (one run each) | results.md, "The Spark, session 3" |
| Ontario, Alberta, Saskatchewan, BC; two providers want it | presentation-outline.md, part 1 |
