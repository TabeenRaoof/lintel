"""
Backend names for the command line: "text_layer", "ocr_rules", "rules", "vlm:<model>".

The imports sit inside the function so that, for example, running the text-layer backend doesn't
require Tesseract or a model server to be installed.
"""

import os

from lintel.verification.contract import Verifier

BACKEND_HELP = (
    "text_layer (PDF text only) | ocr_rules (always OCR) | rules (text layer, else OCR) | "
    "vlm:<ollama model>, e.g. vlm:qwen2.5vl:7b"
)


def make_verifier(name: str) -> Verifier:
    if name == "text_layer":
        from lintel.verification.text_layer import TextLayerVerifier

        return TextLayerVerifier()

    if name == "ocr_rules":
        from lintel.verification.ocr import OcrVerifier

        return OcrVerifier()

    if name == "rules":
        from lintel.verification.pipeline import RulesVerifier

        return RulesVerifier()

    if name.startswith("vlm:"):
        from lintel.verification.vlm import VisionVerifier

        model = name.removeprefix("vlm:")
        return VisionVerifier(model=model, ollama_url=os.environ.get("OLLAMA_URL"))

    raise ValueError(f"Unknown backend {name!r}. Choose from: {BACKEND_HELP}")
