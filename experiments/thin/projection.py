"""Offline control: add only validated projected fragments to the unmodified SDK output."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.compare import both_directions
from experiments.coverage.diagnose import flow_grid, project
from experiments.occlusion.detail import fingers
from experiments.occlusion.evaluate import sample
from experiments.side11.bench import variants
from experiments.thin.evaluate import sequence


def cases(root):
    for mode in ("offset", "diagonal", "opposite"):
        for seed in range(7304, 7312):
            for speed in (4, 12, 24):
                for camera in (0, -4):
                    frames, labels, _ = sequence(seed, speed, camera, mode)
                    masks = [label == 2 for label in labels]
                    yield mode, f"{seed}/{speed}/{camera}", frames, masks
    for seed in (41, 42, 43):
        for speed in (4, 12, 24):
            for sign in (-1, 1):
                frames, masks = fingers(seed, speed, sign)
                yield "finger", f"{seed}/{speed}/{sign}", frames, [skin for skin, gap in masks]
    for tag, frames in sample(root):
        if len(frames) == 5:
            yield "game", tag, frames, None


def filter_background(pairs, grid):
    # A background texel can be visible in both inputs but occluded in
    # between. Suppress its projection only if the grid has a clear mode.
    flow = np.rint(grid[..., :2]).astype(np.int32)
    motions, count = np.unique(flow.reshape(-1, 2), axis=0, return_counts=True)
    if 2 * count.max() <= count.sum():
        return pairs
    dx, dy = motions[count.argmax()]
    x, y, u, v = pairs
    keep = np.maximum(abs(u-x-dx), abs(v-y-dy)) >= 4
    return pairs[:, keep]


def compare(gpus, frames, guarded=False):
    a, b = frames[0], frames[-1]
    base = gpus["base"].interpolate_batch(a, b, 4)
    before = flow_grid(gpus["base"], a.shape, 0)
    gpus["span"].interpolate_batch(a, b, 4)
    after = flow_grid(gpus["span"], a.shape, 0)
    pairs = both_directions(a, b, after, before, 4)
    if guarded:
        pairs = filter_background(pairs, before)
    return base, project(a, b, pairs, 2, base)


def evaluate(gpus, shots, file, guarded=False):
    with file.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("mode case width step roi_pixels base_roi new_roi changed better worse base_abs new_abs".split())
        for mode, tag, frames, masks in shots:
            base, projected = compare(gpus, frames, guarded)
            for i in range(1, 4):
                a, b = base[i-1], projected[i-1]
                diff = cv2.inRange(cv2.absdiff(a, b), (0, 0, 0), (0, 0, 0)) == 0
                old, new = (cv2.absdiff(im, frames[i]) for im in (a, b))
                roi = (0, 0, 0) if masks is None else (
                    masks[i].sum(), old[masks[i]].sum(), new[masks[i]].sum())
                x, y = (err[diff].sum(axis=1) for err in (old, new))
                writer.writerow((mode, tag, a.shape[1], i, *roi, len(x), (x > y).sum(),
                                 (x < y).sum(), x.sum(), y.sum()))
            stream.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("clips", type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--guarded", action="store_true")
    args = parser.parse_args()
    cv2.setNumThreads(3)
    with variants(args.folder, args.adapter, ["base", "span"], False) as devices:
        tag = "guarded" if args.guarded else "projection"
        evaluate(devices, cases(args.clips), args.folder / f"{tag}-{args.adapter}.csv", args.guarded)
