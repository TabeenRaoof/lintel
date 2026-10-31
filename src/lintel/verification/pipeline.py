"""
The rules pipeline (Build Plan, "Verification pipeline" steps 1-3):

  1. If the upload is a PDF with a text layer, read it directly (fast, exact).
  2. Otherwise render the pages, fix rotation, score sharpness, OCR, and apply the same rules.

This is the fast tier's rules part, and the "rules baseline" in the evaluation.
"""

from pathlib import Path

from lintel.verification.contract import CheckResult
from lintel.verification.ocr import OcrVerifier
from lintel.verification.text_layer import NoTextLayerError, TextLayerVerifier


class RulesVerifier:
    name = "rules"

    def __init__(self):
        self.text_layer = TextLayerVerifier()
        self.ocr = OcrVerifier()

    def check(self, files: list[Path]) -> CheckResult:
        try:
            result = self.text_layer.check(files)
        except NoTextLayerError:
            result = self.ocr.check(files)
        result.backend = self.name  # `source` still says text_layer or ocr_rules
        return result

    def describe(self) -> dict:
        return {"backend": self.name, **self.ocr.describe()}
