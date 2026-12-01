"""Hold detection, deduplication and best-frame selection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

# Working size the moving-average-difference is computed at. Small enough to
# blur out compression noise, large enough to notice a panel change.
MAD_SIZE = (123, 240)  # (width, height)

# Two consecutive frames are "still" when their mean absolute difference is
# below this. Measured on a 15 fps recording: the still distribution sits at
# p50 = 0.05, p75 = 0.72, while scrolling frames are well above 3.
MAD_THRESHOLD = 1.5

# A hold must last at least this many frames. A resting artifact shows up as a
# 6-8 frame still run at 15 fps (0.4-0.5 s); 4 keeps a margin for a slightly
# faster scroll without letting compression flicker become a cell.
MIN_HOLD_FRAMES = 2

# Deduplication works in two stages.
#
# Stage one is a cheap gate: two panels whose coarse 123x240 grayscale versions
# differ by less than GATE_MAD are *candidates* for being the same artifact.
# Measured across 90 holds, every real duplicate sat below 4.3 while unrelated
# panels started above 6.
GATE_MAD = 6.0

# Stage two is decisive: count pixels whose gray level differs by more than
# STRONG_DIFF_LEVEL, over the band that identifies an artifact (main stat,
# rarity, level badge, substats -- 15% to 65% of the panel height).
#
# Measured on candidate pairs: the same display is pixel-identical (ratio ~0,
# the video encoder reproduces a static panel exactly), while the closest
# *different* artifacts of the same set and slot sit around 0.0129. 0.0045
# keeps a >=2x margin below that while still catching a changed substat line
# that lands in the 54-65% region the old 0.50 band missed entirely.
STRONG_DIFF_LEVEL = 30
DUP_RATIO = 0.0045

# The band compared by the dedupe, as a fraction of panel height. Above it lies
# the title bar (identical for every artifact of a set), below it the set
# bonuses and flavour text (identical for every artifact of a set). The bottom
# edge sits at 0.65: the green set-name line runs at ~46% and the trailing
# substats just below it, so a 0.50 floor left those lines out of the
# comparison and two artifacts that differed only in their last substat read
# as the same panel.
IDENTITY_TOP = 0.15
IDENTITY_BOTTOM = 0.65


@dataclass
class Hold:
    """A run of near-identical frames, i.e. one artifact being displayed."""

    start: int
    length: int
    frame: np.ndarray
    sharpness: float = 0.0
    coarse: Optional[np.ndarray] = field(default=None, repr=False)
    # True when this hold is short and sits on a recording seam (first hold of
    # a non-first file, or last hold of a non-last file), so the capture may
    # have cut its panel off. The merge self-reports such holds in
    # suspected_misses; when a complete version of the same panel arrives from
    # a sibling recording, the sheet prefers that frame over the truncated one.
    boundary_short: bool = field(default=False, repr=False)


def coarse(panel: np.ndarray) -> np.ndarray:
    """Small grayscale version of the panel, used as a cheap similarity gate."""
    gray = cv2.cvtColor(panel, cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray, MAD_SIZE, interpolation=cv2.INTER_AREA).astype(np.int16)


def strong_diff_ratio(a: np.ndarray, b: np.ndarray) -> float:
    """Fraction of pixels whose gray level differs by more than the noise floor.

    Compression noise shifts every pixel a little; a different substat line
    moves a few thousand pixels a lot. Counting only the big moves, and only
    over the part of the panel that carries text, separates the two cases far
    better than any whole-image average.

    Panels may arrive at different resolutions (a downscaled video feed vs the
    full-res capture). Normalize both to the smaller of the two sizes -- shrinking
    is lossless-ish, while upscaling invents edge ringing that reads as a change --
    so a same artifact shown at two scales compares as equal instead of an
    automatic 1.0 mismatch.
    """
    if a.shape[:2] != b.shape[:2]:
        h = min(a.shape[0], b.shape[0])
        w = min(a.shape[1], b.shape[1])
        if a.shape[:2] != (h, w):
            a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA)
        if b.shape[:2] != (h, w):
            b = cv2.resize(b, (w, h), interpolation=cv2.INTER_AREA)
    h = a.shape[0]
    ya, yb = int(h * IDENTITY_TOP), int(h * IDENTITY_BOTTOM)
    ga = cv2.cvtColor(a[ya:yb], cv2.COLOR_BGR2GRAY).astype(np.int16)
    gb = cv2.cvtColor(b[ya:yb], cv2.COLOR_BGR2GRAY).astype(np.int16)
    if ga.shape != gb.shape:
        return 1.0
    return float((np.abs(ga - gb) > STRONG_DIFF_LEVEL).mean())


def sharpness(panel: np.ndarray) -> float:
    gray = cv2.cvtColor(panel, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def scan(frames):
    """Yield the best frame of every stable hold, as it is found.

    Streaming rather than collecting keeps memory flat: a hold is emitted the
    moment the panel starts moving again, so at most one full panel is held.
    """
    prev: Optional[np.ndarray] = None
    cur: Optional[Hold] = None
    still_run = 0

    for idx, frame in frames:
        small = cv2.resize(
            cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY),
            MAD_SIZE,
            interpolation=cv2.INTER_AREA,
        )
        if prev is None:
            mad = 999.0
        else:
            mad = float(np.abs(small.astype(np.int16) - prev.astype(np.int16)).mean())
        prev = small

        if mad <= MAD_THRESHOLD:
            still_run += 1
            score = sharpness(frame)
            if cur is None:
                cur = Hold(start=idx, length=1, frame=frame, sharpness=score)
            else:
                cur.length += 1
                if score > cur.sharpness:
                    cur.sharpness = score
                    cur.frame = frame
        else:
            if cur is not None and still_run >= MIN_HOLD_FRAMES:
                yield cur
            cur = None
            still_run = 0

    if cur is not None and still_run >= MIN_HOLD_FRAMES:
        yield cur


class Deduplicator:
    """Keeps the first sighting of each artifact.

    One instance can span several videos, which is what makes a multi-video
    run collapse overlapping recordings into a single numbered series. Only the
    coarse gate signature is retained per kept artifact, so memory stays small.

    The instance also tracks the two situations where a recording seam can
    silently cost the run a panel, and exposes them for the suspected-miss
    report: short holds that sit on a file boundary (``short_boundary``), and
    cross-file candidate pairs that pass the coarse gate yet read as
    different in the decisive comparison (``gate_mismatches``).
    """

    # A hold is "short" when it lasts no more than this many frames; such a
    # hold at a recording seam is the shape of a panel the capture cut off.
    SEAM_SHORT = 2

    def __init__(self, ratio: float = DUP_RATIO, gate: float = GATE_MAD) -> None:
        self.ratio = ratio
        self.gate = gate
        self.kept: List[Hold] = []
        self._kept_file: List[int] = []
        self._file_index = 0
        self._is_first = True
        self._is_last = True
        # Cross-file candidate pairs that pass the coarse gate yet read as
        # different in the decisive comparison: a real duplicate hidden behind
        # a half-cell at a recording seam would live here, so the count feeds
        # the suspected-miss report.
        self._gate_mismatches = 0
        # Kept holds that are short and sit on a recording seam; the prime
        # suspects for a silently truncated artifact.
        self._short_boundary: List[Hold] = []
        # id(short seam hold) -> (video position, hold) of the longer cross-file
        # version of the same panel, sighted later and dropped as its
        # duplicate, so the sheet can show the complete panel instead of the
        # half. The position is the 0-based index into the video list the CLI
        # passed the frames through in.
        self._complete_version: "dict[int, Tuple[int, Hold]]" = {}

    def begin_file(self, is_first: bool = True, is_last: bool = True) -> None:
        """Advance to the next video and remember whether it touches a seam."""
        self._file_index += 1
        self._is_first = is_first
        self._is_last = is_last

    @property
    def gate_mismatches(self) -> int:
        """Cross-file candidates that passed the coarse gate but read as different."""
        return self._gate_mismatches

    @property
    def short_boundary(self) -> List[Hold]:
        """Kept short holds that sit on a file seam (suspected misses)."""
        return self._short_boundary

    def note_short_boundary(self, hold: Hold, is_first: bool, is_last: bool) -> None:
        """Mark a kept hold that is short and lands on a recording seam."""
        if hold.boundary_short:
            return
        at_seam = (is_first and not self._is_first) or (is_last and not self._is_last)
        if at_seam and hold.length <= self.SEAM_SHORT:
            hold.boundary_short = True
            self._short_boundary.append(hold)

    def complete_version(self, hold: Hold) -> Optional[Tuple[int, Hold]]:
        """Longer cross-file version of a seam-truncated panel, when one was
        sighted and dropped as this hold's duplicate: ``(file index, hold)``,
        or None when the short hold is the only sighting of the panel."""
        return self._complete_version.get(id(hold))

    def offer(self, hold: Hold) -> bool:
        """Return True when this hold is new and should become a cell."""
        hold.coarse = coarse(hold.frame)
        duplicate = False
        for other, other_file in zip(self.kept, self._kept_file):
            if float(np.abs(hold.coarse - other.coarse).mean()) > self.gate:
                continue
            if strong_diff_ratio(hold.frame, other.frame) <= self.ratio:
                duplicate = True
                if (
                    other.boundary_short
                    and hold.length > other.length
                    and other_file != self._file_index
                ):
                    # A truncated seam cell was already kept from another file
                    # and this longer sighting is its complete version.
                    self._complete_version[id(other)] = (self._file_index - 1, hold)
                break
            if other_file != self._file_index:
                self._gate_mismatches += 1
        if duplicate:
            return False
        self.kept.append(hold)
        self._kept_file.append(self._file_index)
        return True


def is_artifact(panel: np.ndarray) -> bool:
    """Separate a real artifact from enhancement material.

    Artifacts carry a dark level badge ("+8") at roughly 30-37% of the panel
    height, in the left third. Materials have no badge, so that area is plain
    parchment and nearly free of dark pixels.
    """
    h, w = panel.shape[:2]
    y0, y1 = int(h * 0.300), int(h * 0.365)
    x0, x1 = int(w * 0.028), int(w * 0.204)
    roi = cv2.cvtColor(panel[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    if roi.size == 0:
        return True
    return float((roi < 110).mean()) > 0.10
