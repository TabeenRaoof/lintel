# The 3-minute talk (Nov 12)

**Status:** approved by Tabeen on Nov 11 (decision 80). It replaces [presentation-outline.md](presentation-outline.md), which is kept as the long (8–10 minute) version.

**The deck:** `data/presentation/Lintel-3min.pptx` (gitignored, because it holds the clip). Five slides, the 49 s clip embedded on slide 3, and this script in the speaker notes. Also there: `Lintel-3min-preview.pdf` (rendered with LibreOffice; the clip shows as its cover image) and `build-deck.js`, the script that builds it.

**Constraint:** 3 minutes is the whole slot, in person or as a submitted video (organizer, Nov 10). No live demo: the 49 s clip from the Spark plays instead.

**Order:** problem, what Lintel does, the demo, then the Spark and how it works. Tabeen's parts 3 and 4 are merged into one slide, since "on site, private, no fees" and "why the Spark" are one argument. The demo comes third so that, in person, running long shortens the Spark slide, not the clip. About 140 words a minute.

| Slide | Time | Words |
| --- | --- | --- |
| 1. The problem, both sides | 0:00–0:35 | 87 |
| 2. What Lintel does | 0:35–0:50 | 40 |
| 3. The demo clip, narrated | 0:50–1:40 | 99, over 49 s |
| 4. On the Spark, and how it works | 1:40–2:45 | 142 |
| 5. Close | 2:45–3:00 | 18 |

386 words in all: about 2 minutes 45 seconds at an even pace, leaving about 15 seconds for pauses.

**The company's name is left out** (Tabeen, Nov 11): the project avoids real vendor names.

---

## 1. The problem, both sides (0:00–0:35)

**Slide:** "Two sides of one problem". Two cards:
- *The housing office:* documents missing, or in the wrong place (a tax notice uploaded as the ID, the ID as the tax notice) → follow-ups the caseworkers can't spare, and delays for families.
- *The applicant:* many documents and many upload boxes, filled one at a time → confusing, especially for older applicants.

Under them: "Two housing providers I supported told me they want this fixed."

**Say:** "For years I've supported housing providers in Ontario, Alberta, Saskatchewan and BC. They all have the same problem. Applications arrive missing documents, or with documents in the wrong place: a tax notice uploaded as the ID, the ID uploaded as the tax notice. Each one means a follow-up from a caseworker the office can't spare, and a delay for the family. For the applicant, it's a wall of upload boxes, and it's confusing, especially for older applicants. Two of those providers told me they want this fixed."

## 2. What Lintel does (0:35–0:50)

**Slide:** "Drop everything in one box". Three steps: drop all the files; every page read (grouped into documents, each to its place); nothing guessed (anything it can't name is left out, and the applicant checks before adding). Under them: "On the office's own machine: here, an NVIDIA DGX Spark".

**Say:** "With Lintel, the applicant drops all their files in one place. A model running on the office's own machine reads every page. It puts each tax document where it belongs and sets aside anything it can't name, instead of guessing."

## 3. The demo clip (0:50–1:40)

**Slide:** the 49 s clip (click it to play; no sound), captioned "Synthetic SPECIMEN documents only. Recorded Nov 10, 2026; the sort is shown 8× faster."

Narration by what's on screen (time it against the clip):

| On screen | Say |
| --- | --- |
| The landing page, the form, "Your application" | "An applicant starts an application. No account, just a private link." |
| Dragging the 13 files, Sort | "They drag in everything at once: tax notices, photos of pages, a T4, a letter, an invoice. Sorting took about 28 seconds on the Spark; it's sped up here." |
| The table, "Add 3 documents" | "Each notice goes to its year, and the Proof of Income Statement to its own place. The T4 and the letter aren't needed. The invoice isn't recognised, so it's left out and deleted. A photo chosen twice is caught. One click adds the three that belong." |
| The caseworker: queue, application, Slot A, Proof of Income, audit log | "The caseworker sees each slot's check, and every step in the audit log." |

## 4. On the Spark, and how it works (1:40–2:45)

**Slide:** "It all ran on the Spark".
- The pipeline as one line: upload → text, or OCR on a photo → rules + Gemma 3 4B read every page → sorted into slots → caseworker decides. Under it: "Together: 16 of 16 documents sorted right. Rules alone: 6. Model alone: 13. (Photos used for tuning.)"
- Three points: on site, no document leaves the building; no fee per document; memory for a much bigger model.
- Two numbers: **20/20** look-alikes the small model let through, flagged by a 32B model; **10/367** real notices it doubted, all photos with little readable text. Caption: "qwen3:32b as a second opinion, tested on the Spark; not in the app yet. Synthetic SPECIMEN pages: counts, not rates."

**Say:** "Everything you just saw ran on the DGX Spark. If I ran a housing office, this box would sit in the building. Tax documents are as sensitive as it gets: here nothing goes to a cloud service, and there's no fee per document.

Each page is read twice: by plain rules on its text, and by a small vision model, Gemma 3 4B, on its image. On the photos I tuned it on, the rules alone sorted 6 of 16 documents right, the model 13, and the two together all 16.

The Spark has the memory for much more. I tested a 32-billion-parameter model on it as a second opinion. It caught all 20 look-alikes the small model had let through, including 11 letters asking for a tax notice. It doubted only 10 of 367 real notices, all photos with little readable text."

*Wording kept on purpose:*
- No speed claim. The clip's own label says the sort took about 28 s on the Spark; the Mac took 15 s (one run each).
- "Tested", not "Lintel does": the second opinion isn't in the app yet.
- "On the photos I tuned it on": 6, 13 and 16 of 16 are development-set numbers.

*Be ready for one question:* the clip shows Slot A "Flagged" with "Pages missing", on a notice that's complete. That's the known weakness of the upload check on photos (OCR reads too little of a photo; results.md, session 3, oddity a). If asked: "the check warns, a person decides, and that photo warning is the next fix." This is in the slide's notes.

## 5. Close (2:45–3:00)

**Slide:** "Lintel. Every document in its place, checked on site." Three cards: fewer follow-ups for the office; one box for the applicant; nothing leaves the building. Then "Thank you", and Tabeen's name and the event.

**Say:** "Fewer follow-ups for the office, one box for the applicant, and no document leaves the building. Thank you."

---

## Playing it, or making the video

- **In person:** open the deck in PowerPoint or Keynote, presenter view on, and click the clip on slide 3 to play it. Google Slides drops videos from an imported deck: the clip would have to be added again from Drive.
- **As a submitted file:** the whole 3 minutes has to be one video. Keynote (free from the App Store) and PowerPoint can both record narration over the slideshow and export it as a movie.
- Use only the 49 s clip `Lintel demo on Spark 2026-11-10.mp4` (the private link is blurred). The other versions show the private link, and no video goes in the repo.

## Numbers used, and where they come from

| Claim | Source |
| --- | --- |
| 20 of 20 look-alikes flagged; 10 of 367 real notices doubted; 11 housing-office letters | results.md, "The Spark, session 3", A3 (recounted from the generator's labels) |
| 6, 13, 16 of 16 documents sorted right (development set) | results.md, "Batch sorting on photos" |
| About 28 s on the Spark, 15 s on the Mac (one run each) | results.md, "The Spark, session 3" |
| Ontario, Alberta, Saskatchewan, BC; two providers want it | presentation-outline.md, part 1 |
