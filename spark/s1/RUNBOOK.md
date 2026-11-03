# Spark session 1: setup and measure (90 minutes)

Decision 69. Two questions decide everything after this session:

1. Does Unsloth fine-tune Gemma 4 on page images on the Spark? (the 12B)
2. How much memory and time does a **16-bit LoRA of the 31B** take per example?

The llama.cpp export and the speed test with several requests at once wait for S2.

**Guardrails:** only this folder goes on the USB stick and the Spark: synthetic, stamped pages and scripts. No real NOA, no photo of one, nothing personal. No Hugging Face token is needed (both models are open).

If something fails, copy the error into the Claude Code chat from your phone or laptop; Claude can answer during the slot.

## Before you go

On the Mac: `uv run python spark/s1/make_kit.py`, then copy `data/spark-s1/lintel-s1/` to a USB stick (about 6 MB). Bring the stick back with the results.

## 0:00 to 0:10: check, start the downloads

Open a terminal on the Spark. The USB stick shows up under `/media/$USER/`: `ls /media/$USER/` prints its name; use that name in place of `<usb>` below. (Connecting from your laptop over SSH instead? Copy the folder with `scp -r data/spark-s1/lintel-s1 <user>@<spark-address>:~/` from the repo on the Mac, and start `tmux` first on the Spark, so a dropped connection doesn't stop a run; `tmux attach` gets you back.)

```bash
cp -r /media/$USER/<usb>/lintel-s1 ~/lintel-s1
cd ~/lintel-s1
./check.sh                                        # GPU, disk, Docker, network speed
nohup ./download.sh > results/download.log 2>&1 &  # 12B (24 GB) and 31B (63 GB), in the background
docker images | grep pytorch || docker pull nvcr.io/nvidia/pytorch:25.11-py3   # skip if listed
```

Check `results/check.txt`: `nvidia-smi` shows the GPU, the disk has at least 120 GB free, Docker answers (if `docker` says "permission denied", put `sudo` in front of the docker commands). **If Docker or the GPU doesn't work, stop**: write down the error and spend the slot on the organizer questions below. A broken setup is fixed before S2, not during this slot.

Downloads: `./ready.sh` shows each model's progress and says COMPLETE when every file is whole (the network line in check.txt tells you roughly how long: 87 GB at 100 MB/s is about 15 minutes).

## 0:10 to 0:20: the container

```bash
cd ~/lintel-s1
docker run --gpus all --ipc=host --ulimit memlock=-1 --ulimit stack=67108864 -it --rm \
  -v "$HOME/lintel-s1":/work -w /work nvcr.io/nvidia/pytorch:25.11-py3 bash
# inside:
./install.sh
```

The last lines must say `CUDA available: True` and print the GPU. If `install.sh` stops with a pip conflict, copy the error to Claude.

## 0:20 to 0:40: the 12B (question 1)

Wait until `./ready.sh` says the 12B is COMPLETE (it works inside the container too).

```bash
python train_smoke.py --model models/gemma-4-12B-it --steps 30 --out results/12b --save-adapter
```

About 5 to 10 minutes. It prints a summary at the end; everything is also in `results/12b/result.json`, even if it crashes. To send Claude the numbers: `cat results/12b/result.json` and paste it into the chat (it holds no personal data).

- **Works:** note `seconds_per_example` and `peak_memory_gb`. Go on.
- **Fails:** copy the error to Claude. If it says the model or architecture isn't supported, the fallback is Gemma 4 E4B (decision 60): `nohup ./download.sh google/gemma-4-E4B-it > results/download-e4b.log 2>&1 &` (16 GB), then the same command with `--model models/gemma-4-E4B-it --out results/e4b`, if time allows. Either way, go on to the 31B.

## 0:40 to 1:10: the 31B in 16-bit (question 2)

Wait until `./ready.sh` says the 31B is COMPLETE.

```bash
python train_smoke.py --model models/gemma-4-31B-it --steps 10 --out results/31b
```

Loading 63 GB takes a few minutes before training starts.

- **Works:** note `seconds_per_example`, `peak_memory_gb` and `memory_after_load_gb`. This is the claim the Spark exists to back up.
- **Out of memory:** run it again with `--load-in-4bit --out results/31b-4bit`. That gives a number for 4-bit, but tells us the 16-bit claim doesn't hold as planned. Copy the error to Claude either way.

## 1:10 to 1:20: optional, if time is left

Check the first step of the export path: merging the 12B's adapter into full weights (writes 24 GB):

```bash
python train_smoke.py --model models/gemma-4-12B-it --steps 5 --out results/12b-merge --merge
ls -la results/12b-merge/merged && rm -rf results/12b-merge/merged   # note it worked, then free 24 GB
```

Files written inside the container belong to root, so delete big ones from inside it.

## 1:20 to 1:30: bring the results home

Leave the container (`exit`), then pack the records only (not the adapter or any weights):

```bash
cd ~/lintel-s1
tar czf /media/$USER/<usb>/lintel-s1-results.tgz \
  --exclude='*/adapter' --exclude='*/merged' --exclude='*/trainer' results
```

Only the records come back (a few hundred KB). The models stay on the Spark if files are kept between sessions; if they aren't, delete `~/lintel-s1/models` before you leave.

## Organizer questions (ask during the waits)

1. Can a job keep running after a slot ends?
2. Do files (the 87 GB of models) stay on the Spark between sessions?
3. Is the next slot bookable back to back? S2 (12B training) is planned for Nov 6–7, S3 (31B) Nov 7–8, S4 Nov 9.
4. Can your laptop reach the Spark over the network (to copy files without a USB stick)?
5. Is anyone else's job likely to share the GPU during your slot?

Write the answers in `results/notes.txt`.
