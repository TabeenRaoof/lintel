# Spark session 2: the API (2 hours)

Decisions 70 and 71. You can use the Spark only through its API, and only on the Spark itself. Two parts:

- **A. Measure.** Needs no permission and installs nothing (Python's standard library only).
  1. `load.py`: pages per minute when 1, 4, 8 and 16 requests arrive at once, each measured twice. That's the "one machine for the office" number.
  2. `ask.py`: the model's answer for 616 pages, scored later on the Mac in the same way as every other model.
  3. Optional, at most 50 minutes: `second.py`, qwen3:32b reading the text of the pages gemma3:4b called a notice.
- **B. The app on the Spark, for the Nov 12 demo.** Only with the organizer's OK, because it puts Python packages and Tesseract in your home folder.

Order: A1, then A2 in the background. Ask the organizer about B while A2 runs. A3 and B both come after A2 and can run together; if time is short, B comes first, because it decides the demo.

**Guardrails:** only this folder goes on the Spark: synthetic pages stamped SPECIMEN, and the app's code. No real NOA, and no photo of one. Type the API key when a script asks for it. Never save it in a file and never paste it into the chat.

If something fails, paste the error into the Claude Code chat.

## 0:00 to 0:10: copy the kit

Download `lintel-s2.zip` from your Google Drive on the Spark. Then, in a terminal:

```bash
rm -rf ~/lintel-s1 ~/Desktop/lintel-s1.zip         # yesterday's kit, if it's still there
ls ~/Downloads ~/Desktop | grep lintel-s2           # where the zip landed
unzip -q ~/Downloads/lintel-s2.zip -d ~             # or ~/Desktop/lintel-s2.zip
cd ~/lintel-s2
ls                                                  # RUNBOOK.md app ask.py check common.py demo load.py paths.sh results run_app.sh second.py setup_app.sh
```

Check the end of each line before you press Enter: no stray `~`.

## 0:10 to 0:30: A1, speed with several users

```bash
python3 load.py --model gemma3:4b
```

If the organizer has already told you how many requests their Ollama works on at once (question 5 below), add it: `python3 load.py --model gemma3:4b --note "OLLAMA_NUM_PARALLEL=4"`. If not, write the answer in `results/notes.txt` later.

It asks for the API key; nothing appears while you type it. The first request loads the model. Then it runs every level twice (two rounds) and prints one line per level and round: pages per minute, and seconds per page (median and 95th percentile). At the end comes a table of ranges, lowest to highest, for each level, then round 1 against round 2 over all levels together: whether the Spark keeps its speed as it keeps working (the Mac lost up to a third). It takes about 10 to 25 minutes. Paste both into the chat.

- `HTTP 401` or `403`: the key is wrong. Create a new one in Open WebUI (Settings → Account) and run it again.
- `HTTP 404` or "model not found": run `python3 load.py --model gemma3:4b` again exactly as written; the name must match the model list.

Every request sets its own context size (4,096 tokens, the same as the Mac's fair run), whatever the Spark's server is set to. If someone else is using gemma3:4b with another context size at the same time, Ollama reloads the model between their requests and ours, which shows up as slow or uneven rounds.

The Spark is shared, so someone else chatting during the run slows it down. If the two rounds differ a lot, run it once more straight away (it picks other pages each run and saves to a new file), before A2.

## 0:30: A2, the answers (runs in the background)

Run A2 after A1, not during it: running both at once would spoil the speed numbers. Once A2 has run, the model answers recently seen pages faster, so a speed run after A2 would look better than it is.

```bash
read -r -s -p "API key: " OLLAMA_API_KEY; echo; export OLLAMA_API_KEY
nohup python3 ask.py --model gemma3:4b > results/ask.log 2>&1 &
tail -3 results/ask.log                             # progress; run it again any time
```

It sends 616 pages, 4 at a time, and takes about 10 to 30 minutes. If it stops, run the `nohup` line again: it carries on where it stopped. The last lines of `results/ask.log` give a rough score. The real scoring runs on the Mac.

While it runs, ask the organizer about part B (below). If they say yes, `./setup_app.sh` can run now: it doesn't use the model.

## After A2: A3, a second opinion from qwen3:32b (optional, at most 50 minutes)

Only once `tail -3 results/ask.log` says "answers in ...". In the same terminal (the key is still set):

```bash
nohup python3 second.py > results/second.log 2>&1 &
tail -4 results/second.log                          # progress; run it again any time
```

qwen3:32b can't see images, so it gets the text of page 1, read by Tesseract on the Mac and already in the kit. It's asked only about the pages gemma3:4b called a notice: the look-alikes first, then the real notices. Thinking is switched off. It stops starting new pages after 50 minutes by itself. The last lines say how many look-alikes and how many real notices it would flag for a caseworker. A doubt from the second opinion is only ever a caseworker flag, never a warning for the applicant. If it stops early, run the `nohup` line again: it carries on.

## B, the app on the Spark (only with the organizer's OK)

Ask the organizer first:

> May I put Python packages and the Tesseract OCR program in my own home folder? No admin rights, nothing changes for other users, and deleting the folder undoes it.

If yes:

```bash
cd ~/lintel-s2
./setup_app.sh
```

It takes about 5 minutes. The last lines should show a Tesseract version, `missing libraries: none` and `app imports: OK`. If anything says FAILED or lists a missing library, paste `cat results/setup-app.txt` into the chat.

Then start the app:

```bash
./run_app.sh
```

It asks for the API key, then a caseworker password you choose now. It's for this demo only: 10 characters or more, and not a password you use anywhere else. Open **http://localhost:8765** in Firefox on the Spark and sign in as `casey.ontario` with that password.

Try the demo:
- The batch: drag the 13 files in `~/lintel-s2/demo/photos/batch/` (11 photos, `G01-invoice.pdf` and `G02-proof-of-income-2025.pdf`) onto the box, as one adult's batch. Use a new application: older ones have no optional slots. The rules and gemma3:4b sort the pages together (decision 76). Expect P01 in Slot A, P02 in Slot B, G02 in "Proof of Income Statement (optional)", P12 "wrong year", and these tagged and set to "Don't use": the T4, the letter and the GST/HST notice ("Not part of this application"), the invoice G01 ("Not recognised"), and D01, a copy of P02's page 2 ("Duplicate"). `demo/photos/README.md` shows what the rules, gemma3:4b and both together did on the Mac.
- Single documents: the files in `~/lintel-s2/demo/pack/`, as `demo/pack/README.md` says.

Note what works and what doesn't. `Ctrl+C` in the terminal stops the app. Anything the app shows here comes from the Spark's Tesseract (5.3.4, against 5.5.4 on the Mac), so it's a Spark result: write it down as one, apart from the Mac's numbers.

If the organizer says no, skip part B. The demo then runs on your Mac, and the Spark's part is the numbers from part A.

## 1:30 to 1:50: bring the results home

```bash
cd ~/lintel-s2
tail -5 results/ask.log                             # finished? (it says "answers in ...")
tail -5 results/second.log                          # if A3 ran: stop it first if it's still going (below)
tar czf ~/Desktop/lintel-s2-results.tgz results
```

Upload `lintel-s2-results.tgz` to your Google Drive. It holds the answers, timings and logs: no key and nothing personal.

To stop A3 before packing: `pkill -f second.py`. The answers so far are kept.

## Before you leave

- Sign out of Google and Open WebUI in Firefox.
- Leave `~/lintel-s2` in place if files stay in your account until Nov 12: the app needs it for the demo. Otherwise delete it with `rm -rf ~/lintel-s2`.

## Organizer questions

1. May I put Python packages and Tesseract in my home folder (part B)?
2. Do files stay in my account until Nov 12?
3. On Nov 12: same account, same models, and can the Spark's screen go to the projector?
4. How do the judges score Spark use when students get only the chat and the API?
5. How many requests does the Spark's Ollama work on at once (`OLLAMA_NUM_PARALLEL`), and how many models can it keep loaded (`OLLAMA_MAX_LOADED_MODELS`)? A request can't set or read these, and the speed numbers depend on them.

Write the answers in `results/notes.txt`.
