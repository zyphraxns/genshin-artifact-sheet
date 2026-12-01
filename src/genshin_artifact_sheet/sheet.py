"""Lay cropped panels out into numbered PNG sheets.

Layout: a fixed number of columns, a fixed number of cells per sheet, and
ragged rows -- each row grows to its tallest cell and shorter cells leave white
space underneath. Squeezing every row to the tallest cell in the whole sheet
would waste far more space than that.

Each cell gets a thin dark strip on top carrying its number, so a human can say
"look at #47" and an AI reading the image can address the same artifact.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence, Tuple

import cv2
import numpy as np

STRIP_HEIGHT = 26
STRIP_BGR = (45, 45, 45)
NUMBER_SCALE = 0.52
NUMBER_BGR = (255, 255, 255)
GAP = 8
PADDING = 10
BORDER_BGR = (120, 120, 120)
FOOTER_HEIGHT = 40
FOOTER_BGR = (45, 45, 45)
FOOTER_TEXT_BGR = (255, 255, 255)
FOOTER_SCALE = 0.55


@dataclass
class Cell:
    image: np.ndarray
    number: int
    # True when the crop step left the panel uncut (no-flavour tag, full
    # captured height). The strip shows a * next to the number and the
    # index.json field says the same, so the chunkier block is not mistaken
    # for a missed crop.
    untrimmed: bool = False


def _resize_to_width(image: np.ndarray, width: int) -> np.ndarray:
    if image.shape[1] == width:
        return image
    scale = width / image.shape[1]
    target = (width, max(1, int(round(image.shape[0] * scale))))
    return cv2.resize(image, target, interpolation=cv2.INTER_AREA)


def _cell(cell: Cell, width: int) -> np.ndarray:
    body = _resize_to_width(cell.image, width)
    strip = np.full((STRIP_HEIGHT, width, 3), STRIP_BGR, dtype=np.uint8)
    text = "#%d" % cell.number
    if cell.untrimmed:
        text += " *"
    cv2.putText(
        strip,
        text,
        (6, 19),
        cv2.FONT_HERSHEY_SIMPLEX,
        NUMBER_SCALE,
        NUMBER_BGR,
        1,
        cv2.LINE_AA,
    )
    return np.vstack([strip, body])


def compose(
    cells: Sequence[Cell],
    columns: int,
    cell_width: int,
    footer: str = "",
) -> np.ndarray:
    """Arrange cells into one sheet image, with an optional footer band."""
    if not cells:
        raise ValueError("nothing to compose")

    tiles = [_cell(c, cell_width) for c in cells]
    rows = [tiles[i : i + columns] for i in range(0, len(tiles), columns)]
    row_heights = [max(t.shape[0] for t in row) for row in rows]

    canvas_w = PADDING * 2 + columns * cell_width + (columns - 1) * GAP
    footer_band = FOOTER_HEIGHT if footer else 0
    canvas_h = PADDING * 2 + sum(row_heights) + (len(rows) - 1) * GAP + footer_band
    canvas = np.full((canvas_h, canvas_w, 3), 255, dtype=np.uint8)

    y = PADDING
    for row, height in zip(rows, row_heights):
        for index, tile in enumerate(row):
            x = PADDING + index * (cell_width + GAP)
            canvas[y : y + tile.shape[0], x : x + cell_width] = tile
            cv2.rectangle(
                canvas,
                (x, y),
                (x + cell_width - 1, y + tile.shape[0] - 1),
                BORDER_BGR,
                1,
            )
        y += height + GAP

    if footer_band:
        canvas[-footer_band:, :] = FOOTER_BGR
        cv2.putText(
            canvas,
            footer,
            (PADDING, canvas_h - footer_band + 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            FOOTER_SCALE,
            FOOTER_TEXT_BGR,
            1,
            cv2.LINE_AA,
        )
    return canvas


def fit_long_edge(image: np.ndarray, max_edge: int) -> np.ndarray:
    """Downscale so the longer side is at most max_edge (never upscale)."""
    h, w = image.shape[:2]
    longest = max(h, w)
    if longest <= max_edge:
        return image
    scale = max_edge / longest
    return cv2.resize(
        image,
        (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
        interpolation=cv2.INTER_AREA,
    )


def build(
    cells: Sequence[Cell],
    columns: int,
    per_sheet: int,
    cell_width: int,
    max_edge: int,
) -> List[Tuple[int, np.ndarray]]:
    """Split cells into sheets; returns [(first number, sheet image)]."""
    out: List[Tuple[int, np.ndarray]] = []
    total_pages = max(1, (len(cells) + per_sheet - 1) // per_sheet)
    for start in range(0, len(cells), per_sheet):
        chunk = cells[start : start + per_sheet]
        footer = "Page %d/%d | items %d-%d of %d" % (
            start // per_sheet + 1,
            total_pages,
            chunk[0].number,
            chunk[-1].number,
            len(cells),
        )
        sheet_image = compose(chunk, columns, cell_width, footer)
        out.append((chunk[0].number, fit_long_edge(sheet_image, max_edge)))
    return out


def overview(sheets: Sequence[np.ndarray], columns: int = 6, thumb_width: int = 260) -> np.ndarray:
    """A single thumbnail sheet of every produced page, for a quick glance."""
    thumbs = [_resize_to_width(s, thumb_width) for s in sheets]
    rows = [thumbs[i : i + columns] for i in range(0, len(thumbs), columns)]
    row_heights = [max(t.shape[0] for t in row) for row in rows]
    canvas_w = PADDING * 2 + columns * thumb_width + (columns - 1) * GAP
    canvas_h = PADDING * 2 + sum(row_heights) + (len(rows) - 1) * GAP
    canvas = np.full((canvas_h, canvas_w, 3), 255, dtype=np.uint8)
    y = PADDING
    for row, height in zip(rows, row_heights):
        for index, tile in enumerate(row):
            x = PADDING + index * (thumb_width + GAP)
            canvas[y : y + tile.shape[0], x : x + thumb_width] = tile
            cv2.rectangle(canvas, (x, y), (x + thumb_width - 1, y + tile.shape[0] - 1), BORDER_BGR, 1)
        y += height + GAP
    return canvas
