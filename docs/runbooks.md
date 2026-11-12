# Runbooks

Step-by-step commands for the things only Tabeen can run: the model benchmark, the DGX Spark sessions, the real held-out evaluation, and the demo. Every command runs from the repo root unless it says otherwise.

## 0. Datasets

| Folder | Seed | Use |
| --- | --- | --- |
| `data/dev` | 2026 | Development: thresholds and rules were tuned here. Don't report these numbers as results. |
| `data/test` | 7331 | Held-out test set: the numbers in [results.md](results.md). Never tune on it. |
| `data/smoke` | 2026, 5% scale | 35 items, for trying things quickly |

Regenerate any of them (same seed gives the same set):

```bash
uv run python -m lintel.generator --out data/test --seed 7331
```

## 1. Mac: vision-model benchmark (T10)

Ollama runs natively on the Mac (decision 2). **It must be 0.34.1 or later** (`ollama --version`; the Mac has 0.40.13 since decision 52). Older versions give Gemma 4 a fixed, low image budget (~268 tokens per page), which handicaps it on small text.

**Use the exact tags below.** Ollama's plain `qwen3-vl:8b` and `qwen3-vl:32b` tags point to the *Thinking* versions, and `gemma4:12b`'s default tag doesn't say which quantization it is. Every model here is the instruction-tuned version at Q4_K_M, the same as the 7B baseline (decision 49).

```bash
ollama serve                         # or open the Ollama app
ollama pull qwen2.5vl:7b             # the Build Plan's baseline
ollama pull qwen3-vl:8b-instruct
ollama pull gemma4:12b-it-q4_K_M
```

The 20-item check per model runs on the dev set, so nothing about the model is tuned on the test set:

```bash
for model in qwen2.5vl:7b qwen3-vl:8b-instruct gemma4:12b-it-q4_K_M; do
  uv run python -m lintel.evaluation run --manifest data/dev/manifest.jsonl \
    --backend "vlm:$model" --limit 20 --out "eval_results/bench-${model//[:\/]/_}.jsonl" \
    --report-out "eval_results/bench-${model//[:\/]/_}.md"
done
```

Then the full test set for **each** model, one request at a time so the latency numbers are comparable (decision 51):

```bash
for model in qwen3-vl:8b-instruct gemma4:12b-it-q4_K_M; do
  uv run python -m lintel.evaluation run --manifest data/test/manifest.jsonl \
    --backend "vlm:$model" --out "eval_results/test-vlm-${model//[:\/]/_}.jsonl" \
    --report-out "eval_results/test-vlm-${model//[:\/]/_}.md"
done
uv run python -m lintel.evaluation compare eval_results/test-vlm-qwen3-vl_8b-instruct.jsonl \
  eval_results/test-vlm-gemma4_12b-it-q4_K_M.jsonl
```

A run that stops halfway resumes where it left off if you rerun the same command.

## 2. DGX Spark: session 1 (T11)

**Replaced by Spark plan v2:** the session-1 runbook is now [spark/s1/RUNBOOK.md](../spark/s1/RUNBOOK.md) (decision 69). The steps below are the old plan (large-model evaluation only), kept for the record.

**Before the slot:** ask the organizers the questions in the Build Plan (sudo, preinstalled Ollama or Docker, whether models persist between slots, back-to-back slots, jobs outliving a slot, network access from a laptop).

**Never put real NOAs on the Spark** (guardrail 3). Only `data/test` (synthetic) goes there.

```bash
# On your Mac: package the code and the synthetic test set
tar czf lintel-spark.tgz --exclude=.venv --exclude=data/dev --exclude=data/smoke \
  --exclude=reference --exclude=.env --exclude=frontend/node_modules .
scp lintel-spark.tgz <user>@<spark-host>:~

# On the Spark
mkdir lintel && cd lintel && tar xzf ../lintel-spark.tgz
curl -LsSf https://astral.sh/uv/install.sh | sh        # if uv isn't there
ollama --version || curl -fsSL https://ollama.com/install.sh | sh   # needs sudo; must be 0.34.1+ (decision 52)
ollama serve &                                          # if not already running
ollama pull qwen3-vl:32b-instruct     # not plain :32b, which is the Thinking version
ollama pull gemma4:31b-it-q4_K_M
journalctl -u ollama --no-pager | tail -50              # record the model/quant lines it logs
```

Session 1 checklist, about 60 minutes:

1. **20-item benchmark per model** (about 5 minutes each):
   ```bash
   uv run python -m lintel.evaluation run --manifest data/test/manifest.jsonl \
     --backend vlm:qwen3-vl:32b-instruct --limit 20 --out eval_results/spark-bench-qwen3-vl-32b.jsonl
   ```
2. **Parallel requests:** rerun with `--workers 4` into a new `--out` file and compare seconds per item. If faster, use it for the full run. (Ollama's `OLLAMA_NUM_PARALLEL` setting may need raising.)
3. **Image resolution check** (Build Plan finding 14): if tax-year errors cluster on photos, raise `IMAGE_MAX_SIDE` in `src/lintel/verification/vlm.py` (default 1280) and rerun the 20 items.
4. **Decide 32B vs the other** from the 20-item numbers (and drop the 72B unless both disappoint).

Copy results back after every session: `scp <user>@<spark-host>:~/lintel/eval_results/* eval_results/`.

## 3. Spark: full runs (T12)

```bash
nohup uv run python -m lintel.evaluation run --manifest data/test/manifest.jsonl \
  --backend vlm:qwen3-vl:32b-instruct --workers 4 --out eval_results/test-vlm-qwen3-vl-32b.jsonl \
  --report-out eval_results/test-vlm-qwen3-vl-32b.md > run.log 2>&1 &
```

If the slot ends mid-run, the same command resumes in the next slot. Each finished row is already on disk.

## 4. Real held-out evaluation (T17): Tabeen only, without Claude

Guardrail 1: real NOAs never enter this repo or any folder Claude Code can read, and Claude never sees them. Do this in a terminal, not through Claude.

1. Put the photos and PDFs in a private folder **outside** the repo, e.g. `~/private/lintel-real/files/`.
2. Write `~/private/lintel-real/manifest.jsonl` by hand, one line per upload, with `"dataset": "real"`. For example:
   ```json
   {"id": "r01", "files": ["files/r01-p1.jpg", "files/r01-p2.jpg"], "dataset": "real", "input_type": "photo", "true_class": "noa", "true_year": 2024, "true_complete": true, "true_readable": true, "accepted_years": [2024]}
   ```
3. Run with aggregate-only mode. Nothing per item is written anywhere, and only counts come out:
   ```bash
   uv run python -m lintel.evaluation run --manifest ~/private/lintel-real/manifest.jsonl \
     --backend rules --aggregate-only --report-out ~/private/lintel-real/rules-counts.md
   ```
   The runner refuses to run real items without `--aggregate-only`, and refuses to mix real and synthetic items.

   The vision models, on the Mac only (Ollama runs locally, so the files never leave it; never the Spark):
   ```bash
   for backend in vlm:qwen2.5vl:7b vlm:qwen3-vl:8b-instruct vlm:gemma4:12b-it-q4_K_M; do
     n=${backend//[:\/]/_}
     uv run python -m lintel.evaluation run --manifest ~/private/lintel-real/manifest.jsonl \
       --backend "$backend" --aggregate-only --report-out ~/private/lintel-real/counts-$n.md
   done
   ```
4. Paste only the counts into the write-up. If the real counts point to a different model than the synthetic comparison did, say so (counts only) and we decide together.

## 5. The demo

**With Docker Compose** (Postgres, API, built front end):

```bash
cp .env.example .env      # then put real random values in it
docker compose up --build
# open http://localhost:8000
```

**Without Docker** (SQLite, two terminals):

```bash
SEED_CASEWORKER_PASSWORD='<10+ chars>' uv run python -m lintel.app.seed
uv run uvicorn lintel.app.main:create_app --factory --reload --port 8000
cd frontend && npm install && npm run dev      # http://localhost:5173, proxies /api to :8000
```

Demo users: `casey.ontario` and `jordan.ontario` (Northbrook Housing Office, ON), `riley.alberta` (Prairie Gate Housing Services, AB), with the password from `SEED_CASEWORKER_PASSWORD`.

Demo documents: generate the demo pack the day before, with the demo's date:

```bash
uv run python -m lintel.generator.demo --out data/demo --application-date 2026-11-12
```

It writes eight SPECIMEN-stamped files with tax years that match a new application on that date, checks each one with the rules pipeline, and writes `data/demo/README.md`: which slot to upload each file to, the result it should get, and the applicant's exact message. If any line says DIFFERENT, don't use that file on stage.

| File | Shows |
| --- | --- |
| `01-noa-2024-downloaded.pdf` | The everyday case: "Looks good, tax year 2024 found" |
| `02-noa-2025-photos-p1.jpg` + `-p2.jpg` | Two phone photos, page 2 sideways: passes |
| `03-noa-2021-wrong-year.pdf` | The warning names the year found and the year needed |
| `04-t4-slip.pdf` | "It looks like a T4 slip" |
| `05-noa-2024-page-1-only.pdf` | Missing pages |
| `06-noa-2025-blurry-photo-p1.jpg` | "We couldn't read this clearly" |
| `07-housing-office-letter.pdf` | Not an NOA (the document the 7B vision model got wrong) |
| `08-reassessment-2024-scanned.pdf` | A scanned reassessment: passes |

## 6. Everyday photos for the easy negatives (T6)

About 20 photos of ordinary things that aren't documents: a desk, a meal, a street, a pet, a whiteboard. **Nothing personal**: no faces, screens, mail, addresses, licence plates or documents of any kind.

1. Take them as JPEG. iPhones save HEIC by default, which the portal doesn't accept: Settings → Camera → Formats → Most Compatible, or export as JPEG.
2. Put them in `data/everyday/` (gitignored, never committed).
3. Write the manifest and run the checks:
   ```bash
   uv run python -m lintel.evaluation photos-manifest data/everyday
   uv run python -m lintel.evaluation run --manifest data/everyday/manifest.jsonl --backend rules \
     --out eval_results/everyday-rules.jsonl --report-out eval_results/everyday-rules.md
   ```
   Repeat with `--backend vlm:<model>` for the vision models.

Every photo should get a warning. The "Document type" section of the report shows whether the warning says "not an NOA" (right) or "couldn't read this" (the synthetic non-document images get the second; real photos are the real test).

## 7. Print pack: a real camera, no real NOA

Photos of printed synthetic documents test the checks on a real phone camera, real paper and real light, with no real NOA anywhere (guardrail 1, decision 56). 16 documents, 36 pages: 11 NOAs and reassessments, a wrong-year NOA, page 1 only, a T4, a housing-office letter and a GST/HST "Notice of assessment".

1. Build it (already built in `data/print/`; rebuilding with the same date gives the same pack):
   ```bash
   uv run python -m lintel.generator.print_pack build
   ```
   `data/print/README.md` lists the documents and confirms each one gets its expected result as a clean PDF, so any error on the photos comes from the camera.
2. Print `data/print/print-pack.pdf` on Letter paper, single-sided, at actual size (100%, not "fit to page"). Black and white is fine. Each page shows its document (P01–P16) in the bottom-right corner.
3. Before taking photos: turn off location for the camera (Settings → Privacy & Security → Location Services → Camera → Never), set Settings → Camera → Formats → Most Compatible (JPEG), and keep anything personal out of the frame (faces, mail, screens, other papers). Claude may open these photos to see why a check failed.
4. Photograph each document the way an applicant would: one photo per page, in page order, each one a person could read. Vary it across documents: kitchen table, desk, held in the hand, daylight, lamp light, at an angle, with shadows.
   - The same pages again under other conditions: another folder such as `P07-dark` or `P07-angle`. No reprint needed.
   - A photo taken badly on purpose (too blurry or dark to read): a folder whose name contains `unreadable`, such as `P07-unreadable`. The checker should then warn.
5. Move the photos to the Mac as JPEG without location (in Photos: File → Export, Kind JPEG, location information unticked) and put each document's photos in its folder, `data/print/photos/P01/` to `P16/` (already created). Photos are sorted by file name, which is the order they were taken.
6. Write the manifest:
   ```bash
   uv run python -m lintel.generator.print_pack manifest
   ```
   Nothing is written until everything is right: it refuses HEIC files, photos with location data, a folder that isn't named after a document, and a photo count that doesn't match the printed pages. Documents without photos yet are listed and left out.
7. Run the checks, or tell Claude the photos are in:
   ```bash
   uv run python -m lintel.evaluation run --manifest data/print/manifest.jsonl --backend rules \
     --out eval_results/print-rules.jsonl --report-out eval_results/print-rules.md
   uv run python -m lintel.evaluation run --manifest data/print/manifest.jsonl \
     --backend vlm:gemma4:12b-it-q4_K_M --out eval_results/print-gemma.jsonl \
     --report-out eval_results/print-gemma.md
   ```

### Batch 2: the honest test (decision 57)

Batch 1 is the development set: Claude looked at it and fixes the photo reading with it. Batch 2 is scored **before anyone looks at it**, and never goes into training. 20 documents, 45 pages: 15 NOAs and reassessments that should pass, a wrong-year NOA, page 1 only, a T4, a housing-office letter and a GST/HST "Notice of assessment". Its own seed, so none of its pages appear in batch 1.

1. Already built in `data/print-2/` for the same application date as batch 1 (slots for 2024 and 2025). `data/print-2/README.md` lists the documents; every clean PDF gets its expected result. To rebuild it the same: `uv run python -m lintel.generator.print_pack build --batch 2 --application-date 2026-10-31`.
2. Print `data/print-2/print-pack.pdf` as in step 2 above. Each page shows "Print pack 2, P01" to "P20", so it can't be mixed up with batch 1's pages.
3. Take the photos as in steps 3 and 4 above, except that **Claude doesn't open these photos** until batch 2 has been scored. Vary the conditions as much as with batch 1.
4. Put each document's photos in `data/print-2/photos/P01/` to `P20/` (already created), then write the manifest:
   ```bash
   uv run python -m lintel.generator.print_pack manifest data/print-2
   ```
   Its items are named `print2-...`, so they never mix with batch 1's.
5. Tell Claude the photos are in. Before scoring, Claude commits the evaluation code and the rules as they are and records that commit with the results; nothing changes between the freeze and the score. Then the rules and Gemma 4 12B run on `data/print-2/manifest.jsonl` (`eval_results/print2-rules.jsonl`, `eval_results/print2-gemma.jsonl`).

## 8. Lessons from the Spark sessions (Nov 10)

- **Check a kit zip before unzipping it:**
  ```bash
  ls -lh --time-style=long-iso lintel-s2.zip
  unzip -l lintel-s2.zip | head -5                        # the entries' dates are the build's
  unzip -l lintel-s2.zip | grep -c 'demo/photos/batch/.'  # how many batch files
  ```
  Firefox saves a download whose name is taken as `lintel-s2(1).zip`, so move the old zip aside first.
- **`unzip -o` never deletes a file:** clear `demo/photos/batch` before unzipping a new kit over an old one.
- **`ls -h` shows MiB, rounded up:** 157M is about 164 MB.
- **On the Mac (zsh), don't put `# comments` on a command line:** an interactive zsh passes them to the command as arguments. (The comments above are for bash on the Spark.)
- **The caseworker password is set on the first run only** (the seed never changes it). Open the caseworker page on the same host as the applicant tab: both `localhost` or both `127.0.0.1`.
- **Restart the app after every pull or commit** (Ctrl+C, then start it again). A running server keeps its old Python code but serves the new front-end files, and the mix shows wrong text (the Mac on Nov 10).
- **Screenshots and recordings:** Firefox's print to PDF puts the page's address, the private link, in the header. GNOME's screencast records the whole screen unless you choose a selection.
