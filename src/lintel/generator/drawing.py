"""
A small drawing helper: a stamped page plus a random offset applied to everything drawn on it.

The offset (a few points in each direction, different for each document) stops the rules from
depending on exact coordinates: real NOAs are printed, scanned and cropped slightly differently.
"""

import random

import pymupdf

from lintel.generator.stamp import new_page

FONTS = {"regular": "helv", "bold": "hebo", "mono": "cour"}


class Sheet:
    def __init__(self, document: pymupdf.Document, rng: random.Random, dx: float, dy: float):
        self.page = new_page(document)  # always stamped (see stamp.py)
        self.rng = rng
        self.dx = dx
        self.dy = dy

    def text(self, x: float, y: float, text: str, size: float = 9.5, style: str = "regular"):
        self.page.insert_text(
            (x + self.dx, y + self.dy), text, fontsize=size, fontname=FONTS[style]
        )

    def text_right(
        self, right_x: float, y: float, text: str, size: float = 9.5, style: str = "regular"
    ):
        """Text whose right edge sits at right_x (for amount columns)."""
        width = pymupdf.get_text_length(text, fontname=FONTS[style], fontsize=size)
        self.text(right_x - width, y, text, size, style)

    def lines_of_text(
        self,
        x: float,
        y: float,
        lines: list[str],
        size: float = 9.0,
        leading: float = 13.0,
        style: str = "regular",
    ) -> float:
        """Several lines, one under another. Returns the y below the last line."""
        for line in lines:
            self.text(x, y, line, size, style)
            y += leading
        return y

    def line(self, x0: float, y0: float, x1: float, y1: float, width: float = 0.6):
        self.page.draw_line((x0 + self.dx, y0 + self.dy), (x1 + self.dx, y1 + self.dy), width=width)

    def box(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        width: float = 0.8,
        fill: tuple | None = None,
    ):
        rect = pymupdf.Rect(x0 + self.dx, y0 + self.dy, x1 + self.dx, y1 + self.dy)
        self.page.draw_rect(rect, width=width, fill=fill, color=(0, 0, 0))
