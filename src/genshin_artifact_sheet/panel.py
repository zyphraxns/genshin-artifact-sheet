"""Locate the artifact detail panel inside the game window."""

from __future__ import annotations

import statistics
from typing import List, Optional, Tuple

import cv2
import numpy as np

Rect = Tuple[int, int, int, int]

# Height / width ratio of the artifact detail panel, measured on a 1920x1200
# recording (492 x 960). The game UI keeps this ratio when it scales, so the
# height can be derived from the detected width.
PANEL_ASPECT = 1.952

# The header bar's first fully saturated row sits about one pixel below the
# panel's top edge, so step back by that much to keep the top border.
TOP_TRIM = 0.002


def _longest_run(mask: np.ndarray, min_len: int) -> Tuple[Optional[int], Optional[int]]:
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return None, None
    breaks = np.flatnonzero(np.diff(idx) > 1)
    starts = np.concatenate(([0], breaks + 1))
    ends = np.concatenate((breaks, [idx.size - 1]))
    lengths = idx[ends] - idx[starts] + 1
    best = int(np.argmax(lengths))
    if lengths[best] < min_len:
        return None, None
    return int(idx[starts[best]]), int(idx[ends[best]])


def _panel_in_frame(frame: np.ndarray) -> Optional[Rect]:
    """Detect the panel by its saturated header bar.

    The header bar is the only wide, highly saturated, flat-coloured run in the
    upper third of the frame that sits in the right half. Its horizontal extent
    is exactly the panel width.
    """
    h, w = frame.shape[:2]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    min_len = int(w * 0.18)
    for y in range(int(h * 0.05), int(h * 0.45)):
        row = hsv[y]
        mask = (row[:, 1] > 70) & (row[:, 2] > 90)
        x0, x1 = _longest_run(mask, min_len)
        if x0 is None or x1 is None:
            continue
        if x0 < w * 0.5:
            continue
        width = x1 - x0 + 1
        top = max(0, y - int(round(width * TOP_TRIM)))
        height = min(int(round(width * PANEL_ASPECT)), h - top)
        return (x0, top, width, height)
    return None


def calibrate(path: str, samples: int = 25) -> Rect:
    """Vote the panel rectangle over evenly spaced frames."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError("Cannot open video: %s" % path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if total <= 0:
        total = 100000
    step = max(1, total // max(1, samples))

    found: List[Rect] = []
    for k in range(0, total, step):
        if len(found) >= samples:
            break
        cap.set(cv2.CAP_PROP_POS_FRAMES, k)
        ok, frame = cap.read()
        if not ok:
            break
        rect = _panel_in_frame(frame)
        if rect is not None:
            found.append(rect)
    cap.release()

    if len(found) < max(3, samples // 4):
        raise RuntimeError(
            "Could not locate the artifact panel (%d/%d frames matched). "
            "Pass --panel X,Y,W,H measured from a screenshot." % (len(found), samples)
        )

    xs = [r[0] for r in found]
    ys = [r[1] for r in found]
    ws = [r[2] for r in found]
    hs = [r[3] for r in found]
    return (
        int(statistics.median(xs)),
        int(statistics.median(ys)),
        int(statistics.median(ws)),
        int(statistics.median(hs)),
    )


def grab_middle_frame(path: str) -> Optional[np.ndarray]:
    """Read one raw frame near the middle of a video, for saving a debug image when detection fails."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        return None
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    target = total // 2 if total > 1 else 0
    cap.set(cv2.CAP_PROP_POS_FRAMES, target)
    ok, frame = cap.read()
    if not ok:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ok, frame = cap.read()
    cap.release()
    return frame if ok else None


def parse_rect(text: str) -> Rect:
    parts = [p.strip() for p in text.replace("x", ",").split(",") if p.strip()]
    if len(parts) != 4:
        raise ValueError("--panel expects X,Y,W,H")
    return tuple(int(float(p)) for p in parts)  # type: ignore[return-value]
