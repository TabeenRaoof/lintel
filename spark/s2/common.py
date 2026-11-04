"""
Shared by ask.py, load.py and second.py (Spark session 2). Python's standard library only:
nothing can be installed on the Spark.

The Spark's models answer only on the Spark itself, through Open WebUI, which passes Ollama's own
API through at http://localhost:8080/ollama and wants the key from Settings > Account. The same
scripts run on the Mac against a local Ollama (--url http://localhost:11434 --no-key).
"""

import base64
import getpass
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

SPARK_URL = "http://localhost:8080/ollama"
TIMEOUT_SECONDS = 300
NOTICES = {"noa", "reassessment"}


def get_key(no_key: bool) -> str | None:
    """OLLAMA_API_KEY if set, else asked for without showing it. Never written to any file."""
    if no_key:
        return None
    key = os.environ.get("OLLAMA_API_KEY") or getpass.getpass("API key (not shown): ")
    return key.strip() or None


def call(url: str, key: str | None, path: str, body: dict | None = None) -> dict:
    """GET (no body) or POST JSON; returns the server's JSON answer."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url.rstrip("/") + path, data=data)
    request.add_header("Content-Type", "application/json")
    if key:
        request.add_header("Authorization", f"Bearer {key}")
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


def load_set(folder: Path) -> tuple[dict, list[dict]]:
    """The request settings (the app's prompt, schema and options) and one row per page."""
    settings = json.loads((folder / "request.json").read_text())
    lines = (folder / "requests.jsonl").read_text().splitlines()
    return settings, [json.loads(line) for line in lines if line.strip()]


def chat_body(model: str, settings: dict, jpeg: bytes) -> dict:
    """Exactly what the app sends (lintel.verification.vlm): the prompt, the page, the settings."""
    message = {
        "role": "user",
        "content": settings["prompt"],
        "images": [base64.b64encode(jpeg).decode("ascii")],
    }
    rest = {name: value for name, value in settings.items() if name != "prompt"}
    return {"model": model, "messages": [message], **rest}


def ask_once(url: str, key: str | None, model: str, settings: dict, jpeg: bytes) -> dict:
    """One page: the model's answer and the seconds it took, or the error. Never raises."""
    return send_chat(url, key, chat_body(model, settings, jpeg))


def send_chat(url: str, key: str | None, body: dict) -> dict:
    """One chat request: the answer and the seconds it took, or the error. Never raises."""
    start = time.perf_counter()
    try:
        answer = call(url, key, "/api/chat", body)
        record = {
            "content": answer["message"]["content"],
            "error": None,
            "prompt_tokens": answer.get("prompt_eval_count"),
            "answer_tokens": answer.get("eval_count"),
            # Did it reason before answering? It shouldn't: thinking is switched off.
            "thought": bool(answer["message"].get("thinking")),
        }
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:300].decode(errors="replace")
        record = {"content": None, "error": f"HTTP {exc.code}: {detail}"}
    except Exception as exc:  # a timeout or a dropped connection is recorded, not fatal
        record = {"content": None, "error": f"{type(exc).__name__}: {exc}"}
    record["seconds"] = round(time.perf_counter() - start, 3)
    return record


def server_details(url: str, key: str | None, model: str) -> dict:
    """What the server says about itself and the model, for the record."""
    info: dict = {"model": model, "url": url}
    try:
        info["server_version"] = call(url, key, "/api/version").get("version")
    except Exception as exc:
        info["server_version"] = f"unknown ({type(exc).__name__})"
    try:
        for entry in call(url, key, "/api/tags").get("models", []):
            if entry.get("name") == model:
                info.update(details=entry.get("details"), size=entry.get("size"))
                info["digest"] = entry.get("digest")
    except Exception as exc:
        info["tags_error"] = f"{type(exc).__name__}: {exc}"
    return info


def percentile(values: list[float], share: float) -> float | None:
    """The value below which `share` of the values fall (nearest rank)."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(share * len(ordered)) - 1))]


def safe_name(model: str) -> str:
    return model.replace(":", "_").replace("/", "_")
