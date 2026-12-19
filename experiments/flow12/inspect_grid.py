"""Compare variants in a fixed band around baseline motion discontinuities."""

import argparse
import csv
import io
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.compare import window
from experiments.coverage.diagnose import flow_grid
from experiments.side11.bench import variants
from experiments.side11.evaluate import report, score
from frayxel.batch_benchmark import windows
from frayxel.model import atomic_write


def jumps(field):
    """Mark both cells if either direction changes by at least one 8px grid step."""
    mask = np.zeros(field.shape[:2], bool)
    for axis in (0, 1):
        delta = np.diff(field, axis=axis)
        gap = np.any(np.sum(delta.reshape(*delta.shape[:2], 2, 2)**2, axis=-1) >= 64, axis=-1)
        view = np.swapaxes(mask, 0, axis)
        view[:-1] |= np.swapaxes(gap, 0, axis)
        view[1:] |= np.swapaxes(gap, 0, axis)
    return mask


def measure(gpus, shots, limit):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(("case", "method", "sse", "edge", "pixels", "band_sse", "band_area",
                     "area", "changed_cells", "jumps", "cells"))
    for name, frames in windows(shots, limit):
        a, b = frames[0], frames[-1]
        h, w = a.shape[:2]
        batch = window(frames)
        for method, gpu in gpus.items():
            pred = gpu.interpolate_batch(a, b, 4)
            grid = flow_grid(gpu, a.shape, 1)
            if method == "base":
                reference = grid
                coarse = flow_grid(gpu, a.shape, 2)
                band = jumps(reference).repeat(8, 0).repeat(8, 1)[:h, :w]
                mask = band.astype(np.uint8)
            elif not np.array_equal(flow_grid(gpu, a.shape, 2), coarse):
                raise RuntimeError(f"{method} changed upstream search on {name}")
            area_sse = 0
            for result, target in zip(pred, frames[1:4]):
                error = cv2.absdiff(result, target)
                area_sse += round(cv2.norm(cv2.copyTo(error, mask), cv2.NORM_L2SQR))
            changed = np.count_nonzero(np.any(reference != grid, axis=2))
            writer.writerow((name, method, *score(batch, pred), area_sse, band.sum(), h*w,
                             changed, jumps(grid).sum(), grid.shape[0]*grid.shape[1]))
    return out.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("shots", type=Path)
    parser.add_argument("--names", nargs="+", default=["base", "near", "compact", "fraction"])
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    if args.names[0] != "base":
        parser.error("List base first")
    cv2.setNumThreads(2)
    with variants(args.folder, args.adapter, [n+"-probe" for n in args.names]) as devices:
        data = measure(dict(zip(args.names, devices.values())), args.shots, args.limit)
    label = "-".join(args.names)
    atomic_write(args.folder / f"grid-{args.adapter}-{label}.csv", data.encode())
    report(data)
