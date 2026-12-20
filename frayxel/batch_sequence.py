"""Score consecutive batches including transitions to and from real frames."""

import argparse
import csv
import io
import math
from pathlib import Path

import cv2
import numpy as np

from .data import triplets
from .gpu import D3D11
from .model import atomic_write
from .sequences import contours, masked_l1

COLUMNS = ("shot", "start", "multiplier", "step", "transition", "pixels",
           "flow_l1", "blend_l1", "channels", "flow_sse", "blend_sse")


def moving_edges(end, target, band):
    current = contours(target)[1]
    still = cv2.inRange(cv2.absdiff(target, end), (0, 0, 0), (12, 12, 12))
    mask = cv2.bitwise_and(cv2.bitwise_not(still), cv2.bitwise_or(band, current))
    return current, mask


def stream(shot):
    """Reconstruct consecutive frames without duplicating shared endpoints."""
    last = end = band = None
    for name, a, mid, b in triplets(shot):
        index = int(name)
        if last is None:
            end = a
            band = contours(a)[1]
            yield index - 1, a, None
        elif index != last + 2 or not np.array_equal(a, end):
            raise ValueError(f"Discontinuous triplets at {shot}/{name}")
        for i, target in ((index, mid), (index + 1, b)):
            current, mask = moving_edges(end, target, band)
            yield i, target, mask
            end, band = target, current
        last = index


def transitions(gpu, window):
    frames = gpu.interpolate_batch(window[0][1], window[-1][1], len(window)-1)
    yield from frame_errors(window, frames)


def frame_errors(window, frames):
    """The first and last frames are real, so their signed residuals are zero."""
    n = len(window) - 1
    start, a, _ = window[0]
    b = window[-1][1]
    zero = np.zeros_like(a, dtype=np.int16)
    previous = previous_blend = zero
    for i in range(1, n + 1):
        _, truth, mask = window[i]
        if i < n:
            prediction = frames[i-1]
            blend = cv2.addWeighted(a, (n-i)/n, b, i/n, 0)
            error = cv2.subtract(prediction, truth, dtype=cv2.CV_16S)
            blend_error = cv2.subtract(blend, truth, dtype=cv2.CV_16S)
            kind = "enter" if i == 1 else "inner"
        else:
            error = blend_error = zero
            kind = "exit"
        yield (start, n, i, kind, cv2.countNonZero(mask),
               int(masked_l1(error, previous, mask)), int(masked_l1(blend_error, previous_blend, mask)),
               truth.size if i < n else 0, round(cv2.norm(error, cv2.NORM_L2SQR)),
               round(cv2.norm(blend_error, cv2.NORM_L2SQR)))
        previous, previous_blend = error, blend_error


def evaluate(root, gpu):
    for shot in sorted(p for p in Path(root).glob("*/*") if p.is_dir()):
        pending = {n: [] for n in range(2, 7)}
        for item in stream(shot):
            for n, window in pending.items():
                window.append(item)
                if len(window) == n + 1:
                    for row in transitions(gpu, window):
                        yield (shot.relative_to(root).as_posix(), *row)
                    # The same endpoint starts the next batch. Drop incomplete
                    # tails at a shot boundary, never pad or concatenate shots.
                    window[:] = [item]


def summarize(rows):
    """Pool pixels, never per-frame dB or MAE values."""
    for n in range(2, 7):
        group = [row for row in rows if row[2] == n]
        if not group:
            continue
        count = len(group) // n
        pixels = sum(row[5] for row in group)
        channels = sum(row[8] for row in group)
        for method, l1, sse in (("flow", 6, 9), ("blend", 7, 10)):
            squared = sum(row[sse] for row in group)
            db = 10 * math.log10(255**2 * channels / squared) if squared else math.inf
            mae = sum(row[l1] for row in group) / (3 * pixels) if pixels else None
            yield n, method, count, db, mae


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--pixel-art", action="store_true", help="verify isolated sprite translations")
    parser.add_argument("--wide-motion", action="store_true", help="extend horizontal motion search")
    parser.add_argument("--half-flow", action="store_true", help="estimate motion at half resolution")
    parser.add_argument("--performance", action="store_true",
                        help="use four candidates (add --half-flow for the SDK performance preset)")
    parser.add_argument("--luma-float16", action="store_true",
                        help="use the SDK default FP16 luminance instead of the historical 8-bit baseline")
    args = parser.parse_args()
    if args.csv.suffix.lower() != ".csv":
        parser.error("Use a .csv output path")
    with D3D11(args.adapter, luma8=not args.luma_float16, performance=args.performance,
               pixel_art=args.pixel_art,
               wide_motion=args.wide_motion, half_flow=args.half_flow) as gpu:
        rows = list(evaluate(args.root, gpu))
    if not rows:
        parser.error("No complete batches found under game/shot")
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(COLUMNS)
    writer.writerows(rows)
    atomic_write(args.csv, buffer.getvalue().encode("utf-8"))
    print("multiplier,method,batches,psnr_db,moving_edge_transition_mae")
    for n, method, count, db, mae in summarize(rows):
        value = "" if mae is None else f"{mae:.5f}"
        print(f"{n},{method},{count},{db:.5f},{value}")


if __name__ == "__main__":
    main()
