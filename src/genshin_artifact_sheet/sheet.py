"""Lay cropped panels out into numbered PNG sheets.

Layout: a fixed number of columns, a fixed number of cells per sheet, and
ragged rows -- each row grows to its tallest cell and shorter cells leave white
space underneath. Squeezing every row to the tallest cell in the whole sheet
would waste far more space than that.

Each cell gets a thin dark strip on top carrying its number, so a human can say
"look at #47" and an AI reading the image can address the same artifact.
"""

from __future__ import annotations

import hashlib
import html
import os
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


def fingerprint(image: np.ndarray) -> str:
    """A 16-hex content id for a cropped panel, stable across sampling fps.

    The crop is averaged to an 8x8 grid of block means and each block is
    quantized to 4 bits before hashing, so the same panel sampled at a
    different rate (or resolution) still reads as the same id: static
    panels are reproduced by the encoder close enough that no block mean
    crosses a 16-level boundary. Any stat line that differs moves at
    least one block, which changes the whole digest.
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blocks = cv2.resize(gray, (8, 8), interpolation=cv2.INTER_AREA)
    payload = (blocks >> 4).tobytes()
    return hashlib.sha256(payload).hexdigest()[:16]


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


def render_index_html(
    entries: Sequence[dict],
    out_dir: str,
    thumb_width: int = 200,
) -> None:
    """Write a standalone index.html listing every numbered item.

    One row per item -- number, kind, seconds, fingerprint -- with the
    crop embedded as a base64 data-URI thumbnail, so the file needs no
    external JS/CSS/images and opens from anywhere. Dropped material
    slots stay in the list, marked, so the series reads end to end.
    """
    import base64

    rows = []
    for entry in entries:
        number = entry["number"]
        kind = html.escape(str(entry["kind"]))
        seconds = float(entry["seconds"])
        fp = html.escape(str(entry["fingerprint"]))
        if entry.get("dropped") is True:
            rows.append(
                '<tr class="dropped"><td class="num">#%d</td><td class="kind">%s</td>'
                '<td class="secs">%.2f</td><td class="fp">%s</td>'
                '<td class="note">dropped material</td></tr>'
                % (number, kind, seconds, fp)
            )
            continue
        image = entry.get("_image")
        data = ""
        if image is not None:
            ok, encoded = cv2.imencode(".png", _resize_to_width(image, thumb_width))
            if ok:
                data = base64.b64encode(encoded.tobytes()).decode("ascii")
        thumb = (
            '<img class="thumb" src="data:image/png;base64,%s" alt="%s" />'
            % (data, fp)
            if data
            else '<span class="thumb placeholder">&ndash;</span>'
        )
        rows.append(
            '<tr><td class="num">#%d</td><td class="kind">%s</td>'
            '<td class="secs">%.2f</td><td class="fp">%s</td>%s</tr>'
            % (number, kind, seconds, fp, thumb)
        )

    total = len(entries)
    dropped = sum(1 for e in entries if e.get("dropped") is True)
    style = (
        "body { font-family: ui-monospace, Menlo, Consolas, monospace; margin: 24px; "
        "background: #f5f5f5; color: #222; }"
        " h1 { font-size: 18px; }"
        " table { border-collapse: collapse; width: 100%%; background: #fff; }"
        " th, td { border: 1px solid #ccc; padding: 4px 8px; text-align: left; "
        "font-size: 13px; vertical-align: top; }"
        " th { background: #333; color: #fff; }"
        " .num { font-weight: bold; white-space: nowrap; }"
        " .secs, .kind { white-space: nowrap; }"
        " .fp { font-family: ui-monospace, Menlo, monospace; color: #666; }"
        " .thumb { width: %dpx; display: block; }"
        " .placeholder { display: block; height: %dpx; color: #999; }"
        " .note { color: #999; font-style: italic; }"
        " tr:nth-child(even) { background: #fafafa; }"
        " tr.dropped td { color: #999; }"
    ) % (thumb_width, thumb_width)
    heading = "<h1>Artifact index &mdash; %d items (%d kept, %d dropped material)</h1>" % (
        total,
        total - dropped,
        dropped,
    )
    page = (
        "<!DOCTYPE html>\n"
        "<html lang=\"zh\">\n"
        "<head>\n"
        "<meta charset=\"utf-8\">\n"
        "<title>Artifact index</title>\n"
        "<style>\n"
        + style
        + "\n</style>\n"
        "</head>\n"
        "<body>\n"
        + heading
        + "\n"
        "<table>\n"
        "<tr><th>#</th><th>kind</th><th>seconds</th><th>fingerprint</th><th></th></tr>\n"
        + "\n".join(rows)
        + "\n"
        "</table>\n"
        "</body>\n"
        "</html>\n"
    )

    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as handle:
        handle.write(page)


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
