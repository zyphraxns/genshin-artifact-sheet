"""Command line entry point."""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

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
    # Set by main once the median panel height is known: True when the panel
    # was captured whole (no-flavour tag) because its content filled the frame.
    untrimmed: bool = False
    # True for a material panel that lost its cell to --drop-material. It
    # keeps its number in the series but never becomes a sheet cell, so
    # external "#47" references do not shift between keep/drop runs.
    dropped: bool = False
    # Middle frame of the hold (start + length // 2): the sample the seconds
    # field is converted from.
    hold_mid: int = 0
    # 16-hex content id, filled in by main once every crop exists, so that
    # index.json and index.html carry one shared, stable identifier.
    fingerprint: str = ""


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
    parser.add_argument("--columns", type=int, default=3, help="columns per sheet (default: 3)")
    parser.add_argument(
        "--per-sheet", type=int, default=6, help="cells per sheet (default: 6)"
    )
    parser.add_argument(
        "--cell-width", type=int, default=492, help="cell width in pixels (default: 492)"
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


def _save_debug_frame(out_dir: str, path: str) -> Optional[str]:
    """Save a raw mid-video frame so a failed detection can be inspected."""
    frame = panel.grab_middle_frame(path)
    if frame is None:
        return None
    target = os.path.join(out_dir, "debug-frame-%s.png" % os.path.basename(path))
    cv2.imwrite(target, frame)
    return target


def _clean_outputs(out_dir: str) -> None:
    """Remove stale artifacts from an earlier run into the same directory."""
    stale = glob.glob(os.path.join(out_dir, "artifacts_*.png"))
    stale += glob.glob(os.path.join(out_dir, "debug-frame-*.png"))
    for name in ("overview.png", "index.json", "report.json", "index.html"):
        path = os.path.join(out_dir, name)
        if os.path.exists(path):
            stale.append(path)
    for path in stale:
        try:
            os.remove(path)
        except OSError:
            pass


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    for flag, value in (
        ("--fps", args.fps),
        ("--columns", args.columns),
        ("--per-sheet", args.per_sheet),
        ("--cell-width", args.cell_width),
    ):
        if value <= 0:
            _log("error: %s must be a positive value, got %s" % (flag, value))
            return 2

    missing = [p for p in args.videos if not os.path.exists(p)]
    if missing:
        _log("error: file not found: %s" % missing[0])
        return 2

    started = time.time()
    os.makedirs(args.out, exist_ok=True)
    _clean_outputs(args.out)
    try:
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
                frame_w, frame_h = video.probe_size(path)
                if (
                    rect[0] < 0
                    or rect[1] < 0
                    or rect[0] + rect[2] > frame_w
                    or rect[1] + rect[3] > frame_h
                ):
                    _log(
                        "error: panel %s exceeds video %dx%d in %s"
                        % (rect, frame_w, frame_h, os.path.basename(path))
                    )
                    return 2
                _log("  panel %s (given)" % (rect,))
            else:
                try:
                    rect = panel.calibrate(path)
                except RuntimeError as exc:
                    target = _save_debug_frame(args.out, path)
                    _log("error: %s" % exc)
                    if target:
                        _log("  debug frame saved to %s" % target)
                    return 1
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
            # seam; a short one is likely a panel the capture cut off, so mark it
            # for the suspected-miss self-report (it disappears at lower sampling
            # rates).
            if seen is not None:
                for pos, hold in enumerate(kept):
                    seen.note_short_boundary(hold, pos == 0, pos == len(kept) - 1)
            short_cells += sum(
                1 for hold in kept if hold.length <= detect.Deduplicator.SEAM_SHORT
            )

            for hold in kept:
                trimmed, tag = crop_mod.trim(hold.frame)
                artifact = detect.is_artifact(hold.frame)
                drop = (not artifact) and not args.keep_material
                # The number is reserved for EVERY hold. A dropped material
                # keeps its slot in the series so an external "#47" always
                # points at the same artifact, no matter whether this run
                # kept or dropped the materials.
                number += 1
                entries.append(
                    Entry(
                        number=number,
                        source=os.path.basename(path),
                        frame_index=hold.start,
                        kind="artifact" if artifact else "material",
                        crop_tag=tag,
                        image=trimmed,
                        dropped=drop,
                        hold_mid=hold.start + hold.length // 2,
                    )
                )
                if drop:
                    report["materials_dropped"] += 1

            report["videos"].append(
                {
                    "file": os.path.basename(path),
                    "panel": list(rect),
                    "holds": found,
                    "kept": len(kept),
                    "duplicates": duplicates,
                }
            )

        kept_entries = [e for e in entries if not e.dropped]
        if not kept_entries:
            _log(
                "error: no artifact panels found in %s"
                % ", ".join(os.path.basename(v) for v in args.videos)
            )
            for target in (_save_debug_frame(args.out, v) for v in args.videos):
                if target:
                    _log("  debug frame saved to %s" % target)
            return 1

        # A "no-flavour" panel was kept at full captured height because no
        # flavour line sat above the bottom bar. Those blocks are visibly
        # chunkier than the median cell, so flag them (strip shows a *, the
        # index says the same) instead of letting readers think a crop was
        # missed.
        if entries:
            median_h = float(np.median([e.image.shape[0] for e in kept_entries]))
            for e in kept_entries:
                e.untrimmed = e.crop_tag == "no-flavour" and e.image.shape[0] > median_h

        # One content fingerprint per numbered item (kept or dropped), so
        # the same panel gets the same 16-hex id no matter the sampling fps.
        for e in entries:
            e.fingerprint = sheet.fingerprint(e.image)

        _log("laying out %d cells ..." % len(kept_entries))
        cells = [
            sheet.Cell(image=e.image, number=e.number, untrimmed=e.untrimmed)
            for e in kept_entries
        ]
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

        if not args.no_overview:
            thumb = sheet.overview([image for _, image in pages])
            cv2.imwrite(os.path.join(args.out, "overview.png"), thumb)

        index_items = []
        for e in entries:
            # frame is the raw sampling index; seconds is what a human can
            # actually point at on a player timeline (frame / fps).
            item = {
                "number": e.number,
                "kind": e.kind,
                "source": e.source,
                "frame": e.frame_index,
                "seconds": round(e.hold_mid / args.fps, 2),
                "fingerprint": e.fingerprint,
                "crop": e.crop_tag,
                "untrimmed": e.untrimmed,
            }
            if e.dropped:
                # No cell was built for it, but it still owns its number.
                item["dropped"] = True
            index_items.append(item)
        index = {
            "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "panel": report["panel"],
            "fps": args.fps,
            "count": len(entries),
            "pages": report["pages"],
            "items": index_items,
        }
        with open(os.path.join(args.out, "index.json"), "w", encoding="utf-8") as handle:
            json.dump(index, handle, ensure_ascii=False, indent=2)

        # Single-file HTML browser of the same series; thumbnails are data
        # URIs so the file opens with no sibling assets or network.
        sheet.render_index_html(
            [
                {
                    "number": e.number,
                    "kind": e.kind,
                    "seconds": round(e.hold_mid / args.fps, 2),
                    "fingerprint": e.fingerprint,
                    "dropped": e.dropped,
                    "_image": None if e.dropped else e.image,
                }
                for e in entries
            ],
            args.out,
        )

        # Self-report the two situations that can silently cost the run a panel:
        # cells built from holds of 2 frames or fewer (lost at lower sampling
        # rates), plus cross-file candidate pairs that passed the coarse gate yet
        # read as different in the decisive comparison.
        suspected = short_cells
        if seen is not None:
            suspected += seen.gate_mismatches

        report["cells"] = len(kept_entries)
        report["suspected_misses"] = suspected
        report["elapsed_seconds"] = round(time.time() - started, 1)
        with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)

        artifacts = sum(1 for e in kept_entries if e.kind == "artifact")
        _log("")
        _log("done in %.1fs" % report["elapsed_seconds"])
        _log(
            "  %d cells (%d artifacts, %d material)" %
            (len(kept_entries), artifacts, len(kept_entries) - artifacts)
        )
        if report["materials_dropped"]:
            _log(
                "  %d material slots dropped from the sheets (numbers reserved)"
                % report["materials_dropped"]
            )
        _log("  %d sheets -> %s" % (len(pages), os.path.abspath(args.out)))
        if report["duplicates_dropped"]:
            _log("  %d duplicate holds dropped" % report["duplicates_dropped"])
        if suspected:
            _log("  %d suspected misses self-reported in report.json" % suspected)
        return 0
    except video.FFmpegMissing as exc:
        _log("error: %s" % exc)
        return 1
    except (cv2.error, RuntimeError) as exc:
        _log("error: %s" % exc)
        return 1
    except ValueError as exc:
        _log("error: %s" % exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
