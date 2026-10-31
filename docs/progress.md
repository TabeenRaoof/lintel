# Progress notes

One short entry per session: what was done, what was decided, what's next.

## 2026-10-30 / 31: scoping and T1–T2

**Done**
- Worked through the Build Plan's first steps: goal and guardrails confirmed, first open questions answered (decisions 1–28).
- Verified with PyMuPDF on CRA's public sample that the tax year can be read from word positions (finding 14).
- Task list approved ([tasks.md](tasks.md)).
- T1: repo skeleton (uv, Python 3.12, pytest, ruff, README, `.env.example`).
- T2: verification contract (`contract.py`), year rule with early-year window (`year_rule.py`), judgment step and single entry point (`decide.py`). 26 tests pass.

**Decided:** portal name Lintel; Ollama native on the Mac; React front end; easy negatives from RVL-CDIP plus local; completeness rule; per-issue warnings.

**Next**
- ~~Tabeen reviews T2~~ Approved.
- T3: evaluation script.
- Nov 2: DGX intro, ask the organizer questions.

## 2026-10-31 overnight: plan

Tabeen asked for everything that doesn't need him to be built overnight (decision 32). Order, each step committed on its own so it can be reviewed or reverted separately:

1. **T3** evaluation script.
2. **T4 + T5** text-layer rules and the synthetic NOA / reassessment generator (they're tested against each other and against CRA's sample).
3. **T6 + T7** negatives (generated locally) and scan / photo versions; generate the dataset into gitignored `data/`.
4. Evaluate the text-layer rules; write the numbers to `docs/results.md`.
5. **T8** OCR rules backend (installs Tesseract with Homebrew); evaluate.
6. **T9** model shortlist (research only); **T10** vision-model backend, tested against a fake Ollama server; runbooks for the Mac benchmark and Spark session 1 (**T11**).
7. **App:** T13 skeleton (FastAPI, Postgres, Alembic, Docker Compose, seed data), T14 applicant flow, T16 caseworker flow with the agency-isolation test, React front end.

**Left for Tabeen (needs a decision, his machine time, or his documents):** approving the model shortlist and downloading models beyond the 7B baseline, Spark sessions, the real held-out evaluation, the RVL-CDIP license call, his ~20 everyday photos, the GitHub repo.
