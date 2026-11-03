"""
Tests for the vision-model backend against a fake Ollama server (no model needed).
"""

import base64
import json
import random

import httpx
import pytest

from lintel.evaluation.backends import make_verifier
from lintel.generator.fake_data import make_faker, make_person
from lintel.generator.noa import NoaSpec, build_noa
from lintel.generator.stamp import save_pdf
from lintel.verification.contract import DocumentClass, Issue, Source
from lintel.verification.decide import verify_document
from lintel.verification.pages import make_page_classifier
from lintel.verification.vlm import VisionVerifier, ollama_client


def fake_ollama(answer: dict | str, seen: list):
    """A fake Ollama server: records each request and returns `answer` as the model's reply."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            body = json.loads(request.content)
            seen.append(body)
            content = answer if isinstance(answer, str) else json.dumps(answer)
            return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.99.0"})
        if request.url.path == "/api/show":
            return httpx.Response(
                200,
                json={
                    "details": {
                        "parameter_size": "8.3B",
                        "quantization_level": "Q4_K_M",
                        "family": "qwen25vl",
                        "format": "gguf",
                    }
                },
            )
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def noa_pdf(tmp_path):
    rng, fake = random.Random(9), make_faker(9)
    path = tmp_path / "noa.pdf"
    save_pdf(
        build_noa(NoaSpec(tax_year=2024, person=make_person(fake, rng), page_count=3), rng), path
    )
    return path


def test_model_answer_sets_type_and_year_rules_set_the_rest(noa_pdf):
    seen = []
    client = fake_ollama(
        {"document_class": "noa", "looks_like": None, "tax_year": 2024, "confidence": 0.9}, seen
    )
    verifier = VisionVerifier("qwen2.5vl:7b", client=client)
    result = verify_document(verifier, [noa_pdf], {2024})

    assert result.source == Source.VLM
    assert result.backend == "vlm:qwen2.5vl:7b"
    assert result.document_class == DocumentClass.NOA
    assert result.tax_year == 2024
    assert result.model_self_report == 0.9  # stored, never used to decide
    assert result.complete is True  # from the rules, not the model
    assert result.noa_pages == [1, 2, 3]
    assert result.issues == []


def test_only_page_one_is_sent_with_a_schema(noa_pdf):
    seen = []
    client = fake_ollama(
        {"document_class": "noa", "looks_like": None, "tax_year": 2024, "confidence": 0.5}, seen
    )
    VisionVerifier("m", client=client).check([noa_pdf])
    request = seen[0]
    assert len(request["messages"][0]["images"]) == 1  # page 1 only
    assert base64.b64decode(request["messages"][0]["images"][0])[:2] == b"\xff\xd8"  # a JPEG
    assert request["format"]["required"] == [
        "document_class",
        "looks_like",
        "tax_year",
        "confidence",
    ]
    assert request["options"]["temperature"] == 0
    assert request["think"] is False  # thinking models answer straight away


def test_model_saying_wrong_year_gives_wrong_year(noa_pdf):
    client = fake_ollama(
        {"document_class": "noa", "looks_like": None, "tax_year": 2022, "confidence": 0.8}, []
    )
    result = verify_document(VisionVerifier("m", client=client), [noa_pdf], {2024})
    assert result.issues == [Issue.WRONG_YEAR]


def test_malformed_model_answer_is_a_failed_check_not_a_crash(noa_pdf):
    client = fake_ollama("this is not json", [])
    result = verify_document(VisionVerifier("m", client=client), [noa_pdf], {2024})
    assert result.issues == [Issue.CHECK_FAILED]
    assert result.error


def test_out_of_range_year_is_rejected(noa_pdf):
    client = fake_ollama(
        {"document_class": "noa", "looks_like": None, "tax_year": 20240, "confidence": 0.8}, []
    )
    result = verify_document(VisionVerifier("m", client=client), [noa_pdf], {2024})
    assert result.issues == [Issue.CHECK_FAILED]


def test_describe_reads_details_from_the_server():
    info = VisionVerifier("qwen2.5vl:7b", client=fake_ollama({}, [])).describe()
    assert info["quantization"] == "Q4_K_M"
    assert info["parameter_size"] == "8.3B"
    assert info["ollama_version"] == "0.99.0"


def test_describe_survives_an_unreachable_server():
    def down(request):
        raise httpx.ConnectError("refused")

    client = httpx.Client(transport=httpx.MockTransport(down))
    info = VisionVerifier("m", client=client).describe()
    assert "server_error" in info


def test_the_key_is_sent_only_when_set(monkeypatch):
    """The Spark's Open WebUI wants a key (OLLAMA_API_KEY); a local Ollama gets none."""
    assert ollama_client("k1").headers["Authorization"] == "Bearer k1"
    assert "Authorization" not in ollama_client(None).headers
    assert "Authorization" not in ollama_client("").headers

    monkeypatch.setenv("OLLAMA_API_KEY", "k2")
    assert make_verifier("vlm:m").client.headers["Authorization"] == "Bearer k2"
    classifier = make_page_classifier("vlm:m", None, "k3")
    assert classifier.client.headers["Authorization"] == "Bearer k3"
    monkeypatch.setenv("OLLAMA_API_KEY", "")
    assert "Authorization" not in make_verifier("vlm:m").client.headers
