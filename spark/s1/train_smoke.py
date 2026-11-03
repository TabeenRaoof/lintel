"""
Spark session 1: a short LoRA fine-tuning run that measures memory and speed (decision 69).

Not the real training. 50 synthetic pages and a few steps, to answer two questions before
dataset v2 is sized: does Unsloth fine-tune Gemma 4 on page images on the Spark, and how much
memory and time does each example take, for the 12B and for the 31B in 16-bit.

Runs inside the container (RUNBOOK.md):

    python train_smoke.py --model models/gemma-4-12B-it --steps 30 --out results/12b
    python train_smoke.py --model models/gemma-4-31B-it --steps 10 --out results/31b

Writes <out>/result.json as it goes, so even a crash leaves a record: the model, 16-bit or
4-bit, load time, seconds per training example, peak GPU memory, the loss at the start and end,
package versions, the error if there was one, and what the model answers for 3 pages it didn't
train on. Labels come from the generator (make_kit.py), never from a model.
"""

import argparse
import json
import statistics
import time
import traceback
from pathlib import Path


def load_examples(data_dir: Path) -> list[dict]:
    """train.jsonl -> conversations with the page image first, as Unsloth's vision trainer
    expects ({"messages": [user: image + prompt, assistant: answer]})."""
    from PIL import Image

    examples = []
    for line in (data_dir / "train.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        with Image.open(data_dir / row["image"]) as opened:
            image = opened.convert("RGB")
        examples.append(
            {
                "id": row["id"],
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image", "image": image},
                            {"type": "text", "text": row["prompt"]},
                        ],
                    },
                    {"role": "assistant", "content": [{"type": "text", "text": row["answer"]}]},
                ],
            }
        )
    return examples


def versions() -> dict:
    from importlib.metadata import PackageNotFoundError, version

    found = {}
    for name in ("torch", "unsloth", "unsloth_zoo", "transformers", "trl", "peft", "accelerate"):
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = None
    return found


def ask(model, processor, example) -> dict:
    """What the trained model answers for one page (greedy, thinking off where supported)."""
    import torch

    user = example["messages"][0]
    image = user["content"][0]["image"]
    prompt_only = [{"role": "user", "content": [{"type": "image"}, user["content"][1]]}]
    try:
        text = processor.apply_chat_template(
            prompt_only, add_generation_prompt=True, enable_thinking=False
        )
    except TypeError:
        text = processor.apply_chat_template(prompt_only, add_generation_prompt=True)
    inputs = processor(image, text, add_special_tokens=False, return_tensors="pt").to("cuda")
    with torch.no_grad():
        output = model.generate(**inputs, max_new_tokens=60, do_sample=False)
    new_tokens = output[:, inputs["input_ids"].shape[1] :]
    return {
        "id": example["id"],
        "expected": example["messages"][1]["content"][0]["text"],
        "got": processor.batch_decode(new_tokens, skip_special_tokens=True)[0].strip(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog="train_smoke.py")
    parser.add_argument("--model", required=True, help="a local model folder (download.sh)")
    parser.add_argument("--data", default="smoke")
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument("--out", required=True)
    parser.add_argument("--load-in-4bit", action="store_true", help="QLoRA, if 16-bit won't fit")
    parser.add_argument("--max-length", type=int, default=2048)
    parser.add_argument("--save-adapter", action="store_true")
    parser.add_argument("--merge", action="store_true", help="also save merged 16-bit weights")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    result: dict = {
        "model": args.model,
        "mode": "4-bit QLoRA" if args.load_in_4bit else "16-bit LoRA",
        "steps": args.steps,
        "started": time.strftime("%Y-%m-%d %H:%M:%S"),
        "status": "running",
    }

    def save() -> None:
        (out / "result.json").write_text(json.dumps(result, indent=2))

    save()
    try:
        import torch  # noqa: I001  (Unsloth must be imported before transformers and trl)
        from unsloth import FastVisionModel
        from unsloth.trainer import UnslothVisionDataCollator
        from transformers import TrainerCallback
        from trl import SFTConfig, SFTTrainer

        result["versions"] = versions()
        result["gpu"] = torch.cuda.get_device_name(0)
        save()

        class StepTimer(TrainerCallback):
            def __init__(self):
                self.seconds: list[float] = []
                self._start = 0.0

            def on_step_begin(self, args, state, control, **kwargs):
                self._start = time.perf_counter()

            def on_step_end(self, args, state, control, **kwargs):
                self.seconds.append(time.perf_counter() - self._start)

        start = time.perf_counter()
        model, processor = FastVisionModel.from_pretrained(
            args.model,
            load_in_4bit=args.load_in_4bit,
            use_gradient_checkpointing="unsloth",
        )
        result["load_seconds"] = round(time.perf_counter() - start, 1)
        result["memory_after_load_gb"] = round(torch.cuda.memory_allocated() / 1e9, 1)
        save()

        model = FastVisionModel.get_peft_model(
            model,
            finetune_vision_layers=False,  # Unsloth's advice for a first run
            finetune_language_layers=True,
            finetune_attention_modules=True,
            finetune_mlp_modules=True,
            r=16,
            lora_alpha=16,
            lora_dropout=0,
            bias="none",
            random_state=3407,
            target_modules="all-linear",
        )
        FastVisionModel.for_training(model)

        examples = load_examples(Path(args.data))
        train, held_out = examples[:-3], examples[-3:]
        train_set = [{"messages": example["messages"]} for example in train]
        timer = StepTimer()
        trainer = SFTTrainer(
            model=model,
            train_dataset=train_set,
            processing_class=processor.tokenizer,
            data_collator=UnslothVisionDataCollator(model, processor),
            callbacks=[timer],
            args=SFTConfig(
                per_device_train_batch_size=1,  # one example per step: seconds per step = per page
                gradient_accumulation_steps=1,
                max_steps=args.steps,
                learning_rate=2e-4,
                warmup_steps=2,
                logging_steps=1,
                optim="adamw_torch",
                weight_decay=0.001,
                lr_scheduler_type="linear",
                seed=3407,
                output_dir=str(out / "trainer"),
                report_to="none",
                save_strategy="no",
                bf16=True,
                remove_unused_columns=False,  # these three are required for vision (Unsloth)
                dataset_text_field="",
                dataset_kwargs={"skip_prepare_dataset": True},
                max_length=args.max_length,
            ),
        )
        torch.cuda.reset_peak_memory_stats()
        start = time.perf_counter()
        trainer.train()
        result["train_seconds"] = round(time.perf_counter() - start, 1)
        steady = timer.seconds[2:] or timer.seconds  # the first steps include warm-up
        result["seconds_per_example"] = round(statistics.median(steady), 2)
        result["seconds_per_step_all"] = [round(s, 2) for s in timer.seconds]
        result["peak_memory_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 1)
        result["peak_reserved_gb"] = round(torch.cuda.max_memory_reserved() / 1e9, 1)
        losses = [entry["loss"] for entry in trainer.state.log_history if "loss" in entry]
        result["loss_first"], result["loss_last"] = losses[0], losses[-1]
        result["status"] = "trained"
        save()

        FastVisionModel.for_inference(model)
        answers = []
        for example in held_out:
            try:
                answers.append(ask(model, processor, example))
            except Exception as exc:  # a failed answer shouldn't hide the training numbers
                answers.append({"id": example["id"], "error": f"{type(exc).__name__}: {exc}"})
        result["answers"] = answers
        save()

        if args.save_adapter:
            model.save_pretrained(str(out / "adapter"))
            processor.save_pretrained(str(out / "adapter"))
        if args.merge:
            start = time.perf_counter()
            model.save_pretrained_merged(str(out / "merged"), processor, save_method="merged_16bit")
            result["merge_seconds"] = round(time.perf_counter() - start, 1)
        result["status"] = "ok"
    except Exception as exc:
        result["status"] = "failed"
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["traceback"] = traceback.format_exc()[-6000:]
        save()
        raise
    result["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save()
    print(json.dumps({k: v for k, v in result.items() if k != "seconds_per_step_all"}, indent=2))


if __name__ == "__main__":
    main()
