"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import cv2

from . import __version__
from . import crop as crop_mod
from . import detect, panel, sheet, video


@dataclass
class Entry:
    number: int
    source: str
    frame_index: int
    kind: str
    crop_tag: str
    image: object
    hold: "detect.Hold" = None


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gas",
        description="Turn a screen recording of the artifact inventory into numbered PNG sheets.",
    )
    parser.add_argument("videos", nargs="+", help="one or more screen recordings")
    parser.add_argument("-o", "--out", default="out", help="output directory (default: out)")
    parser.add_argument(
        "--panel",
        default=None,
        help="panel rectangle as X,Y,W,H; detected automatically when omitted",
    )
    parser.add_argument("--fps", type=float, default=15.0, help="sampling rate (default: 15)")
    parser.add_argument("--columns", type=int, default=4, help="columns per sheet (default: 4)")
    parser.add_argument(
        "--per-sheet", type=int, default=8, help="cells per sheet (default: 8)"
    )
    parser.add_argument(
        "--cell-width", type=int, default=460, help="cell width in pixels (default: 460)"
    )
    parser.add_argument(
        "--max-edge",
        type=int,
        default=1568,
        help="downscale a sheet so its longer side fits this (default: 1568)",
    )
    parser.add_argument(
        "--keep-duplicates",
        action="store_true",
        help="disable deduplication (every hold becomes a cell)",
    )
    parser.add_argument(
        "--keep-material",
        dest="keep_material",
        action="store_true",
        default=True,
        help="keep enhancement material panels (default)",
    )
    parser.add_argument(
        "--drop-material",
        dest="keep_material",
        action="store_false",
        help="skip enhancement material panels",
    )
    parser.add_argument("--no-overview", action="store_true", help="skip the overview thumbnail")
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    return parser


def process_video(
    path: str,
    rect,
    fps: float,
    keep_duplicates: bool,
    seen: Optional[detect.Deduplicator],
) -> Tuple[List[detect.Hold], int, int]:
    """Scan one video and return (new holds, holds found, duplicates)."""
    _log("  scanning %d fps ..." % fps)
    found = 0
    kept: List[detect.Hold] = []
    duplicates = 0
    for hold in detect.scan(video.iter_frames(path, rect, fps=fps)):
        found += 1
        if keep_duplicates or seen is None:
            kept.append(hold)
        elif seen.offer(hold):
            kept.append(hold)
        else:
            duplicates += 1
    return kept, found, duplicates


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    missing = [p for p in args.videos if not os.path.exists(p)]
    if missing:
        _log("error: file not found: %s" % missing[0])
        return 2

    started = time.time()
    os.makedirs(args.out, exist_ok=True)

    entries: List[Entry] = []
    report = {
        "tool": "genshin-artifact-sheet",
        "version": __version__,
        "videos": [],
        "panel": None,
        "cells": 0,
        "duplicates_dropped": 0,
        "materials_dropped": 0,
        "pages": [],
    }

    seen = None if args.keep_duplicates else detect.Deduplicator()

    number = 0
    short_cells = 0
    for idx, path in enumerate(args.videos):
        _log("[%s]" % os.path.basename(path))
        if args.panel:
            rect = panel.parse_rect(args.panel)
            _log("  panel %s (given)" % (rect,))
        else:
            rect = panel.calibrate(path)
            _log("  panel %s (detected)" % (rect,))
        if report["panel"] is None:
            report["panel"] = list(rect)

        if seen is not None:
            seen.begin_file(idx == 0, idx == len(args.videos) - 1)
        kept, found, duplicates = process_video(
            path, rect, args.fps, args.keep_duplicates, seen
        )
        _log("  %d holds, %d new, %d duplicate" % (found, len(kept), duplicates))
        report["duplicates_dropped"] += duplicates

        # The first/last kept hold of a recording that sits mid-run lands on a
        # seam; a short one is likely a panel the capture cut off. Mark it so
        # a complete sighting from a sibling recording can stand in for it, and
        # count it as a suspected miss candidate (it disappears at lower
        # sampling rates).
        if seen is not None:
            for pos, hold in enumerate(kept):
                seen.note_short_boundary(hold, pos == 0, pos == len(kept) - 1)
        short_cells += sum(
            1 for hold in kept if hold.length <= detect.Deduplicator.SEAM_SHORT
        )

        for hold in kept:
            frame = hold.frame
            source = os.path.basename(path)
            if seen is not None:
                complete = seen.complete_version(hold)
                if complete is not None:
                    # This cell is a half panel cut off at a seam and a sibling
                    # recording shows the whole thing: prefer the complete one.
                    complete_index, complete_hold = complete
                    frame = complete_hold.frame
                    source = os.path.basename(args.videos[complete_index])
            trimmed, tag = crop_mod.trim(frame)
            artifact = detect.is_artifact(frame)
            if not artifact and not args.keep_material:
                report["materials_dropped"] += 1
                continue
            number += 1
            entries.append(
                Entry(
                    number=number,
                    source=source,
                    frame_index=hold.start,
                    kind="artifact" if artifact else "material",
                    crop_tag=tag,
                    image=trimmed,
                    hold=hold,
                )
            )

        report["videos"].append(
            {
                "file": os.path.basename(path),
                "panel": list(rect),
                "holds": found,
                "kept": len(kept),
                "duplicates": duplicates,
            }
        )

    if not entries:
        _log("error: no artifact panels found; is this really an inventory recording?")
        return 1

    _log("laying out %d cells ..." % len(entries))
    cells = [sheet.Cell(image=e.image, number=e.number) for e in entries]
    pages = sheet.build(cells, args.columns, args.per_sheet, args.cell_width, args.max_edge)

    for index, (first, image) in enumerate(pages):
        name = "artifacts_%02d.png" % index
        target = os.path.join(args.out, name)
        cv2.imwrite(target, image)
        report["pages"].append(
            {
                "file": name,
                "first_number": first,
                "width": int(image.shape[1]),
                "height": int(image.shape[0]),
            }
        )

    if not args.no_overview and len(pages) > 1:
        thumb = sheet.overview([image for _, image in pages])
        cv2.imwrite(os.path.join(args.out, "overview.png"), thumb)

    index = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "panel": report["panel"],
        "count": len(entries),
        "pages": report["pages"],
        "items": [
            {
                "number": e.number,
                "kind": e.kind,
                "source": e.source,
                "frame": e.frame_index,
                "crop": e.crop_tag,
            }
            for e in entries
        ],
    }
    with open(os.path.join(args.out, "index.json"), "w", encoding="utf-8") as handle:
        json.dump(index, handle, ensure_ascii=False, indent=2)

    # Self-report the two situations that can silently cost the run a panel:
    # cells built from holds of 2 frames or fewer (lost at lower sampling
    # rates), plus cross-file candidate pairs that passed the coarse gate yet
    # read as different in the decisive comparison.
    suspected = short_cells
    if seen is not None:
        suspected += seen.gate_mismatches

    report["cells"] = len(entries)
    report["suspected_misses"] = suspected
    report["elapsed_seconds"] = round(time.time() - started, 1)
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)

    artifacts = sum(1 for e in entries if e.kind == "artifact")
    _log("")
    _log("done in %.1fs" % report["elapsed_seconds"])
    _log("  %d panels (%d artifacts, %d material)" % (len(entries), artifacts, len(entries) - artifacts))
    _log("  %d sheets -> %s" % (len(pages), os.path.abspath(args.out)))
    if report["duplicates_dropped"]:
        _log("  %d duplicate holds dropped" % report["duplicates_dropped"])
    if suspected:
        _log("  %d suspected misses self-reported in report.json" % suspected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
