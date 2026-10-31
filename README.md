# Lintel

Lintel is a fictional housing-application portal for Canadian social-housing agencies. This repo builds one feature: when an applicant uploads a CRA **Notice of Assessment (NOA)**, Lintel checks within seconds that it is an NOA (or a Notice of Reassessment), for a required tax year, complete and readable. It warns the applicant if not, and caseworkers review every result.

It is a solo project for the SFBU NVIDIA DGX Spark Hackathon (final presentation Nov 12, 2026).

- Requirements: [Feature Spec](Feature%20Spec%20—%20NOA%20Upload%20Verification.md), [Build Plan](Build%20Plan%20—%20NOA%20Upload%20Verification.md)
- Decisions: [docs/decisions.md](docs/decisions.md) · Tasks: [docs/tasks.md](docs/tasks.md) · Progress: [docs/progress.md](docs/progress.md)
- Results: [docs/results.md](docs/results.md) · Runbooks: [docs/runbooks.md](docs/runbooks.md) · Model shortlist: [docs/model-shortlist.md](docs/model-shortlist.md)

## Ground rules

- **Synthetic documents only.** Every generated document carries a SPECIMEN stamp and no official marks. Real NOAs never enter this repo.
- **Self-hosted models only.** Documents are never sent to a third-party AI provider; inference goes through Ollama.
- No PDFs or images are committed (see `.gitignore`), and no secrets: configuration comes from `.env` (copy `.env.example`).

## How it works

```text
upload (1..n files) ──▶ verify_document()
                          1. PDF with a text layer? read it directly (no OCR, no model)
                          2. else: find and flatten the page, fix rotation, even out lighting,
                             measure sharpness and brightness, OCR with word positions
                          3. the same rules on both: type, tax year ("Tax year" row), pages
                          4. optional: a self-hosted vision model reads page 1 (type, year)
                          5. decide_issues(): one function turns observations into issues
                      ──▶ warning messages for the applicant, full detail for the caseworker
```

## Setup

Requires [uv](https://docs.astral.sh/uv/) (installs Python 3.12 for the project), Tesseract (`brew install tesseract`), and Node for the front end.

```bash
uv sync                       # Python dependencies
cp .env.example .env          # then put real random values in it
uv run pytest                 # tests
uv run ruff check .           # lint
```

## Run it

```bash
docker compose up --build     # Postgres + API + front end on http://localhost:8000
```

Or without Docker (SQLite), and the full evaluation and model commands: see [docs/runbooks.md](docs/runbooks.md).

```bash
uv run python -m lintel.generator --out data/test --seed 7331                  # synthetic test set
uv run python -m lintel.evaluation run --manifest data/test/manifest.jsonl \
    --backend rules --out eval_results/test-rules.jsonl                       # evaluate
```

On the Mac, run Ollama natively (not in Docker), so it can use the GPU: `ollama serve`.

## Layout

```text
src/lintel/
  verification/   the checks
    contract.py     the result every checker returns, issue codes, the checker interface
    year_rule.py    which tax years an application needs (incl. the early-year window)
    decide.py       observations -> issues; verify_document() is the single entry point
    rules.py        type, tax year and pages from words with positions
    text_layer.py   checker for PDFs with a text layer
    ocr.py          checker for scans and photos (Tesseract)
    pipeline.py     text layer, else OCR (the "rules" checker)
    vlm.py          a self-hosted vision model reads page 1 (via Ollama)
  evaluation/     manifests, the resumable runner, metrics with 95% upper bounds, CLI
  generator/      synthetic NOAs, reassessments, negatives, scans and photos (all stamped)
  app/            FastAPI portal: applicant and caseworker APIs, models, audit, worker
frontend/         React (TypeScript, Vite) front end
migrations/       Alembic database migrations
tests/            pytest
docs/             decisions, tasks, progress, results, runbooks, model shortlist
data/             local only (gitignored): generated datasets, uploads
reference/        local only (gitignored): CRA's public sample NOA, a layout reference
```
