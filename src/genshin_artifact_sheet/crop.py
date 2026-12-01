"""Trim a panel to its essential content.

Every number a build planner needs (main stat, substats, set name, 2-piece and
4-piece bonuses) must survive. Only the flavour text -- the paragraph of lore
under the set bonuses -- may be cut, because it is decoration.

The cut point cannot be a fixed percentage: a 4-piece bonus can wrap over five
lines while a 1-piece bonus is a single line longer than the set name. So the
boundary is found per panel:

1. find the green set-name line (only that line is green; set bonus text and
   flavour text are grey or white),
2. walk down until a body line starts at the left margin -- set bonus lines are
   indented behind a small ring glyph, flavour text is flush left,
3. cut just above that line.
"""

from __future__ import annotations

from typing import Tuple

import cv2
import numpy as np

# Fraction of panel width ignored on each side, so the panel border itself is
# never mistaken for content.
SIDE_MARGIN = 0.03

# A row counts as text when it holds enough dark pixels but is not one solid
# dark band.
MIN_INK = 5
MAX_DARK_FRACTION = 0.40
INK_LEVEL = 150

# Indent, in percent of panel width, below which a body line is "flush left".
SET_BONUS_INDENT = 8.0

# Offset added to the leftmost inked column, to compensate for the border
# pixels that belong to the panel frame.
INDENT_OFFSET = 3.0

# Vertical clearance kept above the flavour text, as a fraction of panel height.
CUT_MARGIN = 0.007

# Last fraction searched for text. A panel whose 4-piece bonus wraps over ten
# lines pushes the flavour text down to ~0.96, so the limit has to sit below it.
BOTTOM_LIMIT = 0.99

# The "Equipped: <name>" bar sits in the last few percent of the panel. A
# flush-left line found down there is that bar, not a flavour paragraph.
EQUIPPED_BAR = 0.945

# Upper / lower bound for the set-bonus search band.
SEARCH_TOP = 0.355
SEARCH_BOTTOM = 0.78


def _row_profile(panel: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    h, w = panel.shape[:2]
    x0, x1 = int(w * SIDE_MARGIN), int(w * (1.0 - SIDE_MARGIN))
    gray = cv2.cvtColor(panel, cv2.COLOR_BGR2GRAY)
    dark = gray[:, x0:x1] < INK_LEVEL
    ink = dark.sum(axis=1)
    fraction = dark.mean(axis=1)
    left = np.full(h, 999.0)
    for y in range(h):
        cols = np.flatnonzero(dark[y])
        if cols.size >= 2:
            left[y] = cols.min() / w * 100.0 + INDENT_OFFSET
    return ink, fraction, left


def _is_text(ink: np.ndarray, fraction: np.ndarray, y: int) -> bool:
    return ink[y] > MIN_INK and fraction[y] < MAX_DARK_FRACTION


def _green_rows(panel: np.ndarray, ink, fraction) -> np.ndarray:
    """Rows whose dark pixels are green -- the set name is the only green text."""
    h = panel.shape[0]
    gray = cv2.cvtColor(panel, cv2.COLOR_BGR2GRAY)
    x0 = int(panel.shape[1] * SIDE_MARGIN)
    x1 = int(panel.shape[1] * (1.0 - SIDE_MARGIN))
    rows = []
    for y in range(int(h * SEARCH_TOP), int(h * SEARCH_BOTTOM)):
        if not _is_text(ink, fraction, y):
            continue
        mask = gray[y, x0:x1] < 175
        if mask.sum() < 10:
            continue
        b, g, r = panel[y, x0:x1][mask].mean(axis=0)
        if (g - (b + r) / 2.0) > 18.0:
            rows.append(y)
    return np.array(rows, dtype=int)


def content_height(panel: np.ndarray) -> Tuple[int, str]:
    """Return (pixel height to keep, reason tag)."""
    h = panel.shape[0]
    ink, fraction, left = _row_profile(panel)
    greens = _green_rows(panel, ink, fraction)

    if greens.size == 0:
        # Material or a panel without set bonuses: keep everything up to the
        # last line of text.
        rows = [y for y in range(int(h * 0.40), int(h * BOTTOM_LIMIT)) if _is_text(ink, fraction, y)]
        if not rows:
            return int(h * BOTTOM_LIMIT), "no-text"
        return min(int(h * BOTTOM_LIMIT), rows[-1] + int(h * 0.014)), "material"

    limit = int(h * BOTTOM_LIMIT)
    bar = int(h * EQUIPPED_BAR)

    # Walk down past the set name line until a body line starts flush left.
    # Set bonus lines hang behind a small ring glyph and are indented; the
    # flavour paragraph is the first thing that is not.
    y = int(greens[0])
    while y < limit and (_is_text(ink, fraction, y) or left[y] > 900):
        y += 1

    cut = None
    while y < limit:
        if _is_text(ink, fraction, y) and left[y] <= SET_BONUS_INDENT:
            cut = y
            break
        y += 1

    # A "flush left" line that deep is not a flavour paragraph: either the
    # Equipped bar, or the tail of a set bonus so long that the panel has no
    # room left. Keeping one blank bar too many never hurts; cutting a 4-piece
    # bonus in half does.
    if cut is not None and cut >= bar:
        cut = None

    if cut is None:
        # Nothing to trim without risking a set-bonus line: keep the panel as
        # it was captured. The game itself clips the overflow, so the bottom
        # edge looks intentional.
        return h, "no-flavour"

    # The flavour paragraph wraps over several lines: step back over every
    # flush-left line so the cut lands above the paragraph, not inside it.
    top = cut
    yy = cut - 1
    while yy > int(greens[0]):
        if _is_text(ink, fraction, yy) and left[yy] <= SET_BONUS_INDENT:
            top = yy
            yy -= 1
        elif not _is_text(ink, fraction, yy):
            yy -= 1
        else:
            break

    floor = int(h * 0.50)
    return max(floor, top - int(h * CUT_MARGIN)), "flavor@%.1f" % (top / h * 100.0)


def trim(panel: np.ndarray) -> Tuple[np.ndarray, str]:
    height, tag = content_height(panel)
    return panel[:height], tag
