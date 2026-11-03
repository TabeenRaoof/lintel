"""
The Spark session 1 kit (decision 69): the training script's data loading, the one part that can
run without the Spark's GPU, and the kit builder's labels.
"""

import importlib.util
import json
from pathlib import Path

from PIL import Image

KIT = Path(__file__).parents[1] / "spark" / "s1"


def load_module(name: str):
    spec = importlib.util.spec_from_file_location(name, KIT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_examples_become_conversations_with_the_image_first(tmp_path):
    (tmp_path / "images").mkdir()
    Image.new("RGB", (40, 60), "white").save(tmp_path / "images" / "a.jpg")
    row = {"id": "a", "image": "images/a.jpg", "prompt": "Classify.", "answer": '{"x": 1}'}
    (tmp_path / "train.jsonl").write_text(json.dumps(row) + "\n\n")

    [example] = load_module("train_smoke").load_examples(tmp_path)

    user, assistant = example["messages"]
    assert [part["type"] for part in user["content"]] == ["image", "text"]
    assert user["content"][0]["image"].size == (40, 60)
    assert user["content"][1]["text"] == "Classify."
    assert assistant == {"role": "assistant", "content": [{"type": "text", "text": '{"x": 1}'}]}


def test_the_training_script_needs_no_gpu_packages_to_import():
    module = load_module("train_smoke")  # torch and Unsloth are imported inside main() only
    assert callable(module.main)


def test_labels_come_from_the_manifest_and_years_only_for_notices():
    make_kit = load_module("make_kit")

    class Item:
        def __init__(self, true_class, true_year):
            from lintel.verification.contract import DocumentClass

            self.true_class, self.true_year = DocumentClass(true_class), true_year

    assert json.loads(make_kit.answer(Item("noa", 2024))) == {
        "document_class": "noa",
        "tax_year": 2024,
    }
    # A T4 has a year on it, but the label asks for the tax year of a notice only.
    assert json.loads(make_kit.answer(Item("other_cra", 2024)))["tax_year"] is None
