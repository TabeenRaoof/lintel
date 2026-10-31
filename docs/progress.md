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
- Tabeen reviews T2 (decisions 25–28 are proposed until then).
- T3: evaluation script.
- Nov 2: DGX intro, ask the organizer questions.
