"""
The Spark session 2 kit (decision 70): answers recorded on the Spark are scored on the Mac, the
kit carries exactly the app's request and no photo metadata, and ask.py talks to the server the
way the app does (with the key, resumable). No Spark or model needed.
"""

import hashlib
import importlib.util
import io
import json
import random
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image

from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.noa import NoaSpec, build_noa
from lintel.generator.stamp import save_pdf
from lintel.verification.contract import DocumentClass, Issue
from lintel.verification.decide import verify_document
from lintel.verification.vlm import (
    CHAT_SETTINGS,
    PROMPT,
    ReplayVisionVerifier,
    first_page_as_jpeg,
)

KIT = Path(__file__).parents[1] / "spark" / "s2"


def load_module(name: str):
    sys.path.insert(0, str(KIT))  # ask.py imports common.py from its own folder
    try:
        spec = importlib.util.spec_from_file_location(f"s2_{name}", KIT / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(KIT))


@pytest.fixture
def noa_pdf(tmp_path):
    rng, fake = random.Random(4), make_faker(4)
    path = tmp_path / "noa.pdf"
    save_pdf(
        build_noa(NoaSpec(tax_year=2024, person=make_person(fake, rng), page_count=3), rng), path
    )
    return path


def write_answers(path: Path, rows: list[dict], model: str = "gemma3:4b") -> Path:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    path.with_suffix(".meta.json").write_text(json.dumps({"model": model, "machine": "spark"}))
    return path


def test_a_recorded_answer_is_used_for_its_own_page(noa_pdf, tmp_path):
    jpeg = first_page_as_jpeg([noa_pdf])
    answer = {"document_class": "noa", "looks_like": None, "tax_year": 2024, "confidence": 0.9}
    row = {"id": "a", "sha256": hashlib.sha256(jpeg).hexdigest(), "content": json.dumps(answer)}
    verifier = ReplayVisionVerifier(write_answers(tmp_path / "answers.jsonl", [row]))

    result = verify_document(verifier, [noa_pdf], {2024})

    assert result.backend == "replay:gemma3:4b"
    assert result.document_class == DocumentClass.NOA
    assert result.tax_year == 2024
    assert result.issues == []
    assert verifier.describe()["recorded"]["machine"] == "spark"


def test_a_page_without_an_answer_or_with_an_error_is_a_failed_check(noa_pdf, tmp_path):
    other = {"id": "b", "sha256": "0" * 64, "content": "{}"}
    missing = ReplayVisionVerifier(write_answers(tmp_path / "a.jsonl", [other]))
    assert Issue.CHECK_FAILED in verify_document(missing, [noa_pdf], {2024}).issues

    sha = hashlib.sha256(first_page_as_jpeg([noa_pdf])).hexdigest()
    failed = {"id": "a", "sha256": sha, "content": None, "error": "HTTP 500: boom"}
    errored = ReplayVisionVerifier(write_answers(tmp_path / "b.jsonl", [failed]))
    assert Issue.CHECK_FAILED in verify_document(errored, [noa_pdf], {2024}).issues


def manifest_line(item_id: str, files: list[str], dataset: str = "synthetic_positive") -> str:
    return json.dumps(
        {
            "id": item_id,
            "files": files,
            "dataset": dataset,
            "input_type": "photo",
            "true_class": "noa",
            "true_year": 2024,
            "accepted_years": [2024],
        }
    )


def photo_with_location(path: Path) -> None:
    image = Image.new("RGB", (300, 400), "white")
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"  # camera make
    exif[0x8825] = {2: (49.0, 15.0, 0.0)}  # GPS latitude
    image.save(path, exif=exif)
    with Image.open(path) as saved:
        assert saved.getexif()  # the test photo really has metadata


def test_the_kit_carries_the_apps_request_and_no_photo_metadata(tmp_path, monkeypatch):
    make_kit = load_module("make_kit")
    monkeypatch.setattr(make_kit, "add_app", lambda out: None)  # needs the built front end
    source = tmp_path / "set"
    source.mkdir()
    photo_with_location(source / "p1.jpg")
    (source / "manifest.jsonl").write_text(manifest_line("print-P01", ["p1.jpg"]) + "\n")
    out = tmp_path / "kit"

    assert make_kit.build({"print": source / "manifest.jsonl"}, out) == 1

    [row] = [
        json.loads(line) for line in (out / "check" / "requests.jsonl").read_text().splitlines()
    ]
    jpeg = (out / "check" / row["image"]).read_bytes()
    assert row["sha256"] == hashlib.sha256(jpeg).hexdigest()
    assert (row["true_class"], row["true_year"], row["set"]) == ("noa", 2024, "print")
    with Image.open(io.BytesIO(jpeg)) as sent:
        assert not sent.getexif()  # no camera, no location
    request = json.loads((out / "check" / "request.json").read_text())
    assert request == json.loads(json.dumps({"prompt": PROMPT, **CHAT_SETTINGS}))


def test_the_kit_refuses_real_documents(tmp_path, monkeypatch):
    make_kit = load_module("make_kit")
    monkeypatch.setattr(make_kit, "add_app", lambda out: None)
    (tmp_path / "manifest.jsonl").write_text(manifest_line("r1", ["x.jpg"], "real") + "\n")
    with pytest.raises(ValueError, match="guardrail 3"):
        make_kit.build({"real": tmp_path / "manifest.jsonl"}, tmp_path / "kit")


class FakeOllama(BaseHTTPRequestHandler):
    """Answers /api/chat like Ollama; records each request's key and model."""

    seen: list = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOllama.seen.append((self.headers.get("Authorization"), body["model"], body["format"]))
        answer = {"document_class": "noa", "looks_like": None, "tax_year": 2024, "confidence": 1}
        self._send({"message": {"content": json.dumps(answer)}, "eval_count": 30})

    def do_GET(self):
        self._send({"version": "0.0.1", "models": [{"name": "gemma3:4b", "details": {}}]})

    def _send(self, data: dict) -> None:
        payload = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


def check_folder(tmp_path: Path, true_classes: list[str]) -> Path:
    """A small check/ folder like the kit's: one tiny page per class given."""
    folder = tmp_path / "check"
    (folder / "images").mkdir(parents=True)
    rows = []
    for index, true_class in enumerate(true_classes):
        buffer = io.BytesIO()
        Image.new("RGB", (20, 20), (index, 0, 0)).save(buffer, format="JPEG")
        (folder / "images" / f"{index}.jpg").write_bytes(buffer.getvalue())
        sha = hashlib.sha256(buffer.getvalue()).hexdigest()
        rows.append(
            {
                "id": f"d{index}",
                "set": "test",
                "image": f"images/{index}.jpg",
                "sha256": sha,
                "true_class": true_class,
                "true_year": 2024,
                "true_readable": True,
            }
        )
    (folder / "requests.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    (folder / "request.json").write_text(json.dumps({"prompt": PROMPT, **CHAT_SETTINGS}))
    return folder


def start(handler) -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


def test_ask_sends_the_key_and_the_apps_schema_and_resumes(tmp_path, monkeypatch, capsys):
    folder = check_folder(tmp_path, ["noa"] * 3)
    server, url = start(FakeOllama)
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key")
    ask = load_module("ask")
    FakeOllama.seen = []
    try:
        args = ["--model", "gemma3:4b", "--url", url, "--set", str(folder)]
        ask.main([*args, "--out-dir", str(tmp_path / "results")])
        ask.main([*args, "--out-dir", str(tmp_path / "results")])  # nothing left to ask
    finally:
        server.shutdown()

    assert len(FakeOllama.seen) == 3
    assert {seen[0] for seen in FakeOllama.seen} == {"Bearer test-key"}
    assert FakeOllama.seen[0][2] == CHAT_SETTINGS["format"]
    answers = (tmp_path / "results" / "answers-gemma3_4b.jsonl").read_text().splitlines()
    assert len(answers) == 3
    assert "test-key" not in "".join(answers)
    meta = (tmp_path / "results" / "answers-gemma3_4b.meta.json").read_text()
    assert "test-key" not in meta
    assert "type right 3/3, year right on notices 3/3" in capsys.readouterr().out


def test_load_measures_every_level_twice_and_reports_the_ranges(tmp_path, capsys):
    folder = check_folder(tmp_path, ["noa"] * 49)  # warm-up + 2 rounds x (12 + 12) pages
    server, url = start(FakeOllama)
    load = load_module("load")
    FakeOllama.seen = []
    try:
        load.main(
            ["--model", "gemma3:4b", "--url", url, "--no-key", "--set", str(folder)]
            + ["--levels", "1", "2", "--out-dir", str(tmp_path / "results"), "--note", "test"]
        )
    finally:
        server.shutdown()

    assert len(FakeOllama.seen) == 49  # no page sent twice
    [saved] = (tmp_path / "results").glob("load-gemma3_4b-*.json")
    result = json.loads(saved.read_text())
    assert [(line["round"], line["at_once"]) for line in result["levels"]] == [
        (1, 1),
        (1, 2),
        (2, 1),
        (2, 2),
    ]
    assert [(line["at_once"], line["rounds"]) for line in result["ranges"]] == [(1, 2), (2, 2)]
    low, high = result["ranges"][0]["pages_per_minute"]
    assert 0 < low <= high and result["note"] == "test"
    assert [line["round"] for line in result["by_round"]] == [1, 2]
    assert result["by_round"][0]["pages"] == 24  # 12 + 12 pages, no errors
    out = capsys.readouterr().out
    assert "ranges over the rounds" in out and "round by round" in out


class FakeTextOllama(BaseHTTPRequestHandler):
    """A text model that calls everything "other"; records each request in full."""

    seen: list = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeTextOllama.seen.append((self.headers.get("Authorization"), body))
        answer = {"document_class": "other", "looks_like": "letter", "tax_year": None}
        self._send({"message": {"content": json.dumps({**answer, "confidence": 1})}})

    do_GET = FakeOllama.do_GET
    _send = FakeOllama._send
    log_message = FakeOllama.log_message


def test_the_second_opinion_reads_the_text_of_the_pages_the_first_model_passed(
    tmp_path, monkeypatch, capsys
):
    make_kit = load_module("make_kit")
    folder = check_folder(tmp_path, ["noa", "other", "noa"])  # d1 is a look-alike
    images = [[folder / "images" / f"{index}.jpg"] for index in range(3)]
    make_kit.write_texts(list(zip(["d0", "d1", "d2"], images, strict=True)), folder)
    first = [  # gemma3:4b called d0 and d1 notices, d2 not
        {"id": "d0", "content": json.dumps({"document_class": "noa"}), "error": None},
        {"id": "d1", "content": json.dumps({"document_class": "noa"}), "error": None},
        {"id": "d2", "content": json.dumps({"document_class": "other"}), "error": None},
    ]
    results = tmp_path / "results"
    results.mkdir()
    write_answers(results / "answers-gemma3_4b.jsonl", first)
    server, url = start(FakeTextOllama)
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key")
    second = load_module("second")
    FakeTextOllama.seen = []
    try:
        args = ["--url", url, "--set", str(folder), "--out-dir", str(results), "--workers", "1"]
        second.main(args)
        second.main(args)  # nothing left to ask
    finally:
        server.shutdown()

    assert len(FakeTextOllama.seen) == 2  # d2 isn't asked: gemma3:4b already said "other"
    keys, bodies = zip(*FakeTextOllama.seen, strict=True)
    assert set(keys) == {"Bearer test-key"}
    first_message = bodies[0]["messages"][0]
    assert "images" not in first_message and first_message["content"].endswith("/no_think")
    assert {body["model"] for body in bodies} == {"qwen3:32b"}
    assert all(body["think"] is False for body in bodies)  # thinking off for qwen3
    assert all(body["options"]["num_ctx"] == 4096 for body in bodies)
    assert bodies[0]["format"] == CHAT_SETTINGS["format"]
    saved = (results / "second-qwen3_32b.jsonl").read_text().splitlines()
    assert [json.loads(line)["id"] for line in saved] == ["d1", "d0"]  # the look-alike first
    assert "test-key" not in "".join(saved) + (results / "second-qwen3_32b.meta.json").read_text()
    out = capsys.readouterr().out
    assert "look-alikes the first model called a notice: 1, asked 1, would flag 1 for a" in out
    assert "real notices the first model called a notice: 1, asked 1, would flag 1 for a" in out
    second_json = json.loads((folder / "second.json").read_text())
    assert second_json["tesseract"] and "{text}" in second_json["prompt"]


def test_the_word_specimen_never_reaches_the_text_model():
    make_kit = load_module("make_kit")
    page = "SPECIMEN\nCommissioner of Revenue (Specimen)\n‘Specimen notice 7\npecimen slip\nSpecial"
    assert make_kit.without_specimen(page) == "Commissioner of Revenue\nnotice 7\nslip\nSpecial"
    assert "specimen" not in make_kit.TEXT_PROMPT.lower()  # no prompt line about the stamp


def test_the_second_opinion_adds_caseworker_flags_and_never_a_warning():
    score = load_module("score")
    noa = {"backend": "replay", "source": "vlm", "document_class": "noa", "issues": []}
    rows = [  # what the first model passed, and one it warned about
        {"item_id": "letter", "should_pass": False, "applicant_warned": False, "result": noa},
        {"item_id": "real", "should_pass": True, "applicant_warned": False, "result": noa},
        {"item_id": "unasked", "should_pass": True, "applicant_warned": False, "result": noa},
        {
            "item_id": "t4",
            "should_pass": False,
            "applicant_warned": True,
            "result": {**noa, "document_class": "other_cra", "issues": ["not_noa"]},
        },
    ]
    second = {"letter": DocumentClass.OTHER, "real": DocumentClass.OTHER, "t4": DocumentClass.OTHER}
    lines = score.second_opinion_lines(rows, second, "qwen3_32b")
    assert lines[1].endswith("let through: 1, asked 1, flagged for the caseworker 1")
    assert lines[2].endswith("passed: 2, asked 1, flagged for the caseworker 1")
    assert lines[3] == "- applicant warnings changed: 0 (must be 0)"
