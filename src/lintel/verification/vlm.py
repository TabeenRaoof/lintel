"""
The vision-model backend: a self-hosted model (through Ollama) reads page 1.

What the model decides, and what it doesn't (Build Plan, "Verification contract"):
  - The model looks at page 1 only and answers: document type, tax year, what it looks like.
    Type and year are on page 1, and sending every page would multiply the time per document.
  - Completeness, readability and which pages belong to the NOA come from the rules pipeline,
    in plain code, never from the model.
  - The model's own confidence number is stored as model_self_report and never used to decide.

The answer is forced into a JSON shape with Ollama's structured outputs (the `format` field is
a JSON schema), then validated with pydantic. A malformed answer raises an error, which
verify_document() turns into a caseworker flag (check_failed), never a crash.

Privacy (guardrail 5): requests go only to OLLAMA_URL, a server we run ourselves or the agency's
own machine on site. The Spark's Open WebUI passes Ollama's API through at <address>/ollama and
wants a key (OLLAMA_API_KEY), sent only when set.
"""

import base64
import hashlib
import io
import json
from pathlib import Path

import cv2
import httpx
import numpy as np
import pymupdf
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from lintel.verification.contract import CheckResult, DocumentClass, Source
from lintel.verification.pipeline import RulesVerifier

DEFAULT_OLLAMA_URL = "http://localhost:11434"
IMAGE_MAX_SIDE = 1280  # page 1 is resized to fit this; recorded with every result
REQUEST_TIMEOUT_SECONDS = 180

PROMPT = """You check documents uploaded to a Canadian housing application portal.
Look at this page and answer in JSON with these fields:
- document_class: "noa" for a Notice of Assessment for income tax, "reassessment" for a Notice of
  Reassessment, "other_cra" for any other tax-agency document (a T4 slip, a T1 return, a GST/HST
  or Canada child benefit notice), "other" for anything else, "unreadable" if the image is too
  blurry or dark to tell.
- looks_like: if it is not an NOA or reassessment, a short name for what it is; otherwise null.
- tax_year: the year printed next to the label "Tax year", as a number, or null. Not the "Date
  issued" year, and not any other year on the page.
- confidence: how sure you are, from 0 to 1."""


class ModelAnswer(BaseModel):
    """The JSON the model must return. Anything else is rejected."""

    document_class: DocumentClass
    looks_like: str | None = None
    tax_year: int | None = Field(default=None, ge=1990, le=2099)
    confidence: float | None = Field(default=None, ge=0, le=1)


# The same shape as a JSON schema, for Ollama's structured outputs.
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "document_class": {"type": "string", "enum": [c.value for c in DocumentClass]},
        "looks_like": {"type": ["string", "null"]},
        "tax_year": {"type": ["integer", "null"]},
        "confidence": {"type": "number"},
    },
    "required": ["document_class", "looks_like", "tax_year", "confidence"],
}

# Everything in the request besides the model and the page. Shared with the Spark kit
# (spark/s2/make_kit.py), so the Spark is asked exactly what the app asks.
CHAT_SETTINGS = {
    "format": ANSWER_SCHEMA,
    # No reasoning before the answer: it would slow every check, and a thinking model could use
    # up num_predict before writing the JSON. Ignored by models that can't think (checked on
    # qwen2.5vl:7b).
    "think": False,
    "stream": False,
    "options": {"temperature": 0, "num_predict": 120},
    "keep_alive": "15m",
}


def first_page_as_jpeg(files: list[Path], max_side: int = IMAGE_MAX_SIDE) -> bytes:
    """Page 1 of the upload as a JPEG, resized so its longest side is at most `max_side`."""
    first = files[0]
    if first.suffix.lower() == ".pdf":
        with pymupdf.open(first) as document:
            pixmap = document[0].get_pixmap(dpi=150)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    else:
        with Image.open(first) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
    return encode_jpeg(image, max_side)


def encode_jpeg(image: Image.Image, max_side: int = IMAGE_MAX_SIDE) -> bytes:
    """An RGB image as a JPEG, resized so its longest side is at most `max_side`."""
    array = np.array(image)
    longest = max(array.shape[:2])
    if longest > max_side:
        scale = max_side / longest
        array = cv2.resize(array, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    buffer = io.BytesIO()
    Image.fromarray(array).save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


def ollama_client(api_key: str | None = None) -> httpx.Client:
    """The HTTP client for the Ollama server, with the key when there is one (never logged)."""
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    return httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS, headers=headers)


class VisionVerifier:
    def __init__(
        self,
        model: str,
        ollama_url: str | None = None,
        rules: RulesVerifier | None = None,
        client: httpx.Client | None = None,
        image_max_side: int = IMAGE_MAX_SIDE,
        api_key: str | None = None,
    ):
        self.model = model
        self.name = f"vlm:{model}"
        self.base_url = (ollama_url or DEFAULT_OLLAMA_URL).rstrip("/")
        self.rules = rules or RulesVerifier()
        # A client can be passed in (tests use a fake server); otherwise make a real one.
        self.client = client or ollama_client(api_key)
        self.image_max_side = image_max_side

    # --- talking to the model ---

    def ask_model(self, jpeg: bytes) -> ModelAnswer:
        response = self.client.post(
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "messages": [
                    {
                        "role": "user",
                        "content": PROMPT,
                        "images": [base64.b64encode(jpeg).decode("ascii")],
                    }
                ],
                **CHAT_SETTINGS,
            },
        )
        response.raise_for_status()
        content = response.json()["message"]["content"]
        return ModelAnswer(**json.loads(content))  # raises if malformed

    # --- the Verifier interface ---

    def check(self, files: list[Path]) -> CheckResult:
        # 1. Pages, completeness and readability from the rules pipeline (plain code).
        rules_result = self.rules.check(files)

        # 2. Type and year from the model, page 1 only.
        answer = self.ask_model(first_page_as_jpeg(files, self.image_max_side))

        # 3. Combine. body_tax_year is cleared: year_mismatch means "the year box and the body
        #    sentence disagree", which is a rules reading, not a model one.
        return rules_result.model_copy(
            update={
                "backend": self.name,
                "source": Source.VLM,
                "document_class": answer.document_class,
                "looks_like": answer.looks_like,
                "tax_year": answer.tax_year,
                "body_tax_year": None,
                "model_self_report": answer.confidence,
            }
        )

    def describe(self) -> dict:
        """Model details as reported by the Ollama server itself, not our own config."""
        info = {"backend": self.name, "model": self.model, "image_max_side": self.image_max_side}
        try:
            version = self.client.get(f"{self.base_url}/api/version").json()
            shown = self.client.post(f"{self.base_url}/api/show", json={"model": self.model})
            shown.raise_for_status()
            details = shown.json().get("details", {})
            info.update(
                {
                    "ollama_version": version.get("version"),
                    "parameter_size": details.get("parameter_size"),
                    "quantization": details.get("quantization_level"),
                    "family": details.get("family"),
                    "format": details.get("format"),
                }
            )
        except (httpx.HTTPError, ValueError) as exc:
            info["server_error"] = f"{type(exc).__name__}: {exc}"
        return info


class ReplayVisionVerifier(VisionVerifier):
    """
    The vision check with answers recorded earlier on another machine: the Spark, whose model
    answers only on the Spark itself (spark/s2/ask.py). The rules part runs here as usual, so the
    result is scored by the normal evaluation, comparable with every other model.

    Each answer is matched to its page by the SHA-256 of the exact JPEG that was sent, so it can
    never land on the wrong page. A page with no answer, or a recorded error, raises, which
    verify_document() turns into check_failed, as a live failure would.
    """

    def __init__(self, answers_path: Path, rules: RulesVerifier | None = None):
        lines = answers_path.read_text(encoding="utf-8").splitlines()
        self.answers = {row["sha256"]: row for row in map(json.loads, filter(str.strip, lines))}
        meta_path = answers_path.with_suffix(".meta.json")
        self.meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
        super().__init__(model=self.meta.get("model", "recorded"), rules=rules)
        self.name = f"replay:{self.model}"

    def ask_model(self, jpeg: bytes) -> ModelAnswer:
        row = self.answers.get(hashlib.sha256(jpeg).hexdigest())
        if row is None:
            raise LookupError("No recorded answer for this page.")
        if row.get("error"):
            raise RuntimeError(f"Recorded error: {row['error']}")
        return ModelAnswer(**json.loads(row["content"]))

    def describe(self) -> dict:
        return {
            "backend": self.name,
            "model": self.model,
            "image_max_side": self.image_max_side,
            "recorded": self.meta,
        }
