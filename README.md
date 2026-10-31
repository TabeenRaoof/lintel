# Lintel

Lintel is a fictional housing-application portal for Canadian social-housing agencies. This repo builds one feature: when an applicant uploads a CRA **Notice of Assessment (NOA)**, Lintel checks within seconds that it is an NOA (or a Notice of Reassessment), for a required tax year, complete and readable. It warns the applicant if not, and caseworkers review every result.

It is a solo project for the SFBU NVIDIA DGX Spark Hackathon (final presentation Nov 12, 2026). The full requirements are in [Feature Spec](Feature%20Spec%20—%20NOA%20Upload%20Verification.md) and [Build Plan](Build%20Plan%20—%20NOA%20Upload%20Verification.md); decisions are logged in [docs/decisions.md](docs/decisions.md) and the task list is in [docs/tasks.md](docs/tasks.md).

## Ground rules

- **Synthetic documents only.** Every generated document carries a SPECIMEN stamp and no official marks. Real NOAs never enter this repo.
- **Self-hosted models only.** Documents are never sent to a third-party AI provider; inference goes through Ollama.
- No PDFs or images are committed by default (see `.gitignore`), and no secrets: configuration comes from `.env` (copy `.env.example`).

## Setup

Requires [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 for the project if needed.

```bash
uv sync                 # create .venv and install dependencies
cp .env.example .env    # then edit values if needed
uv run pytest           # run the tests
uv run ruff check .     # lint
```

On the Mac, run Ollama natively (not in Docker), so it can use the GPU:

```bash
ollama serve            # or open the Ollama app
```

## Layout

```text
src/lintel/
  verification/
    contract.py    the result shape every checker returns, issue codes, the checker interface
    year_rule.py   which tax years an application needs (incl. the early-year window)
    decide.py      observations -> issues; verify_document() is the single entry point
tests/             pytest tests
docs/              decisions log, task list
reference/         local only (gitignored): CRA's public sample NOA, used as a layout reference
```
