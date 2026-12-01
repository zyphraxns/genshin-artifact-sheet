"""Hold detection, deduplication and best-frame selection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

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

# Hold detection alone cannot tell two near-identical panels apart. The MAD test
# compares whole frames at 123x240, so opening the next artifact of the same set
# and slot -- same icon, same rarity, same main stat, only the substat lines
# differ -- moves the average far less than a scroll does. Those two artifacts
# used to land in one hold and one of them was silently lost.
#
# So a still run is also checked for a *panel switch*: the current frame is
# compared against the frame that started the run, over the identity band only,
# and the run is cut where the panel actually differs.
#
# The decisive measure is not how *many* pixels moved but how *densely* they
# moved: take the pixels that moved by more than STRONG_DIFF_LEVEL and find the
# fullest SPLIT_WINDOW square of them.
#
#   peak -- the densest SPLIT_WINDOW square, as a fraction of the square.
#
# A changed stat line is a block of text, so some 12x12 window is almost fully
# moved: real switches measured 0.75-1.00. A global brightness/gamma shift from
# the encoder (it happens at scene cuts) moves many pixels a little, smeared
# over every glyph, so no small window fills up: the worst such frame in the
# test set reached only 0.31 while its *count* of moved pixels was 0.0071 --
# higher than several real switches. Counting pixels alone cannot separate the
# two; the peak can. Across 1214 in-hold frame pairs from two recordings, no
# pair landed between 0.32 and 0.75, so SPLIT_PEAK sits in an empty gap rather
# than on a slope.
#
# The right edge is excluded (SPLIT_X1): the lock and favourite icons live at
# x ~0.75-0.83 and toggling them is not a new artifact.
SPLIT_X1 = 0.62
SPLIT_WINDOW = 12
SPLIT_PEAK = 0.55
# Early-out for the overwhelmingly common case of two identical frames: if
# fewer than this fraction of the band moved at all, no window can be full.
# Set an order of magnitude below the least-moved real switch seen (0.0056).
SPLIT_RATIO = 0.0005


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
    # have cut its panel off. The CLI self-reports such holds in the
    # suspected-miss count of report.json.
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


def identity_band(panel: np.ndarray) -> np.ndarray:
    """The left part of the identity band, as int16 grayscale.

    Same rows as :func:`strong_diff_ratio` uses, but cut at SPLIT_X1 so the
    lock and favourite icons on the right cannot be mistaken for a new artifact.
    """
    h = panel.shape[0]
    ya, yb = int(h * IDENTITY_TOP), int(h * IDENTITY_BOTTOM)
    w = int(panel.shape[1] * SPLIT_X1)
    return cv2.cvtColor(panel[ya:yb, :w], cv2.COLOR_BGR2GRAY).astype(np.int16)


def comparable_bands(a: np.ndarray, b: np.ndarray):
    """Identity bands of two panels, shrunk to a common size when they differ.

    Panels can arrive at different resolutions (a downscaled video feed vs the
    full-res capture). Shrinking to the smaller of the two is the same trick
    :func:`strong_diff_ratio` uses: it is lossless-ish, while upscaling invents
    edge ringing that would read as a change.
    """
    ba, bb = identity_band(a), identity_band(b)
    if ba.shape != bb.shape:
        h = min(ba.shape[0], bb.shape[0])
        w = min(ba.shape[1], bb.shape[1])
        ba = cv2.resize(ba, (w, h), interpolation=cv2.INTER_AREA).astype(np.int16)
        bb = cv2.resize(bb, (w, h), interpolation=cv2.INTER_AREA).astype(np.int16)
    return ba, bb


def panel_switch(band_a: np.ndarray, band_b: np.ndarray) -> bool:
    """True when these two identity bands are different artifacts, not noise.

    The window peak decides; see the SPLIT_* constants for why the number of
    moved pixels cannot. The ratio test is only an early-out: two identical
    frames are the common case, and a band that barely moved cannot contain a
    full window of moved pixels.
    """
    moved = (np.abs(band_a - band_b) > STRONG_DIFF_LEVEL).astype(np.float32)
    if moved.mean() <= SPLIT_RATIO:
        return False
    peak = cv2.boxFilter(moved, -1, (SPLIT_WINDOW, SPLIT_WINDOW), normalize=False).max()
    return float(peak) / (SPLIT_WINDOW * SPLIT_WINDOW) > SPLIT_PEAK


def sharpness(panel: np.ndarray) -> float:
    gray = cv2.cvtColor(panel, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def scan(frames):
    """Yield the best frame of every stable hold, as it is found.

    Streaming rather than collecting keeps memory flat: a hold is emitted the
    moment the panel starts moving again, so at most one full panel is held.

    A still run can hide a panel switch: swapping to the next artifact of the
    same set and slot barely moves the whole-frame average. Each still frame is
    therefore also compared against the frame that opened the run, and a run
    that turns out to hold two different panels is cut where they differ.
    """
    prev: Optional[np.ndarray] = None
    cur: Optional[Hold] = None
    # Identity band of the frame that opened the current hold: the reference a
    # panel switch is measured against.
    cur_band: Optional[np.ndarray] = None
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
            score = sharpness(frame)
            band = identity_band(frame)
            if cur is None:
                cur = Hold(start=idx, length=1, frame=frame, sharpness=score)
                cur_band = band
                still_run = 1
            elif cur_band is not None and panel_switch(band, cur_band):
                # Two artifacts inside one still run: close the first here and
                # start the second at this frame.
                if still_run >= MIN_HOLD_FRAMES:
                    yield cur
                cur = Hold(start=idx, length=1, frame=frame, sharpness=score)
                cur_band = band
                still_run = 1
            else:
                cur.length += 1
                still_run += 1
                if score > cur.sharpness:
                    cur.sharpness = score
                    cur.frame = frame
        else:
            if cur is not None and still_run >= MIN_HOLD_FRAMES:
                yield cur
            cur = None
            cur_band = None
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

    def offer(self, hold: Hold) -> bool:
        """Return True when this hold is new and should become a cell.

        The decisive test is the same :func:`panel_switch` the scanner uses to
        cut a still run: two sightings of one artifact are pixel-identical,
        while two artifacts that differ only in a substat line still move a
        compact block of the identity band. A plain fraction-of-moved-pixels
        test cannot tell those apart -- the smallest real difference measured
        here (ATK 3.1% vs HP 3.1%) moved 0.0015 of the band, well under any
        threshold that still rejects encoder noise.
        """
        hold.coarse = coarse(hold.frame)
        duplicate = False
        for other, other_file in zip(self.kept, self._kept_file):
            if float(np.abs(hold.coarse - other.coarse).mean()) > self.gate:
                continue
            band_a, band_b = comparable_bands(hold.frame, other.frame)
            if not panel_switch(band_a, band_b):
                duplicate = True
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
