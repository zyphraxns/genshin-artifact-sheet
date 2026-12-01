"""Frame streaming from a video file via ffmpeg."""

from __future__ import annotations

import shutil
import subprocess
from typing import Iterator, Tuple

import numpy as np


class FFmpegMissing(RuntimeError):
    pass


def require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise FFmpegMissing(
            "ffmpeg was not found on PATH. Install it first, e.g. 'brew install ffmpeg'."
        )


def probe_size(path: str) -> Tuple[int, int]:
    """Return (width, height) of the first video stream."""
    import cv2

    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError("Cannot open video: %s" % path)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    return w, h


def iter_frames(
    path: str,
    rect: Tuple[int, int, int, int],
    fps: float = 15.0,
) -> Iterator[Tuple[int, np.ndarray]]:
    """Yield (index, BGR frame) of the cropped panel region.

    Only the panel rectangle is handed over the pipe, which keeps the transfer
    rate low enough to stay far ahead of realtime.
    """
    require_ffmpeg()
    x, y, w, h = (int(v) for v in rect)
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-i",
        path,
        "-vf",
        "fps=%s,crop=%d:%d:%d:%d" % (fps, w, h, x, y),
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-",
    ]
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=w * h * 3 * 4
    )
    if proc.stdout is None:
        raise RuntimeError("ffmpeg did not provide a stdout pipe")
    nbytes = w * h * 3
    idx = 0
    try:
        while True:
            chunk = proc.stdout.read(nbytes)
            if not chunk or len(chunk) < nbytes:
                break
            frame = np.frombuffer(chunk, np.uint8).reshape(h, w, 3)
            yield idx, frame
            idx += 1
    finally:
        try:
            proc.stdout.close()
        except Exception:
            pass
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
