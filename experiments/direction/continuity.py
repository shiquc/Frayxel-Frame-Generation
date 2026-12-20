"""Measure adjacent flow fields at the same real frame. Never feed one into the other."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.direction.evaluate import clips, flow_grid, recorded
from experiments.direction.validate import devices


def norm(v):
    return np.sqrt((v*v).sum(axis=-1))


def stable(u, v):
    # Fixed baseline mask so a filter cannot shrink the denominator. Omit
    # near-static regions and wholesale turns. Local occlusions remain possible.
    a = cv2.medianBlur(np.ascontiguousarray(u), 5)
    b = cv2.medianBlur(np.ascontiguousarray(v), 5)
    x, y = norm(a), norm(b)
    return ((x >= 4) & (y >= 4) & (x < 1000) & (y < 1000)
            & ((a*b).sum(axis=-1) > 0.8*x*y) & (np.maximum(x, y) <= 1.5*np.minimum(x, y)))


def measure(u, v, mask):
    a, b = u[mask], v[mask]
    x, y = norm(a), norm(b)
    flip = ((a*b).sum(axis=-1) < 0) & (x >= 2) & (y >= 2)
    speed = np.abs(x-y) > np.maximum(8, 0.5*np.maximum(x, y))
    return len(a), int(flip.sum()), int(speed.sum()), float(norm(a-b).sum(dtype=np.float64))


def boundaries(root, gpus, writer):
    for key, start, rate in [(0, 50, 3), (1, 24, 4), (2, 288, 6)]:
        prev = {}
        for i, (_, frames, _) in enumerate(recorded(root, key, start, rate, 11)):
            a, b = frames[0], frames[-1]
            for mode, gpu in gpus.items():
                gpu.interpolate_batch(a, b, rate)
                g = flow_grid(gpu, a.shape, 0)[2:-2, 2:-2]
                if i:
                    u, v = prev[mode], g[..., :2]
                    if not mode:
                        mask = stable(u, v)
                    writer.writerow([("gow", "spider", "skyrim")[key], start + rate*i, rate, mode,
                                     *measure(u, v, mask)])
                # Both A->P and A->B are defined on A. Negate the first vector.
                prev[mode] = -g[..., 2:]


def head(root, gpus, writer):
    tag, _, frames = next(clips(root, [3], 1920, "screen"))
    if tag != "gow/68":
        raise ValueError(tag)
    for mode, gpu in gpus.items():
        gpu.interpolate_batch(frames[0], frames[-1], 3)
        vx = flow_grid(gpu, frames[0].shape, 0)[..., 0]
        y, x = (np.indices(vx.shape) + 0.5) * 4
        roi = np.maximum(abs(x-209*2.4), abs(y-134*2.4)) <= 12*2.4
        active = (vx > 96).astype(np.uint8)
        count, _, stats, _ = cv2.connectedComponentsWithStats(active * roi, connectivity=4)
        sizes = stats[1:, cv2.CC_STAT_AREA]
        peers = cv2.filter2D(active, -1, np.array([[0,1,0],[1,0,1],[0,1,0]], np.uint8))
        hist = np.bincount(peers[roi & (active > 0)], minlength=5)
        writer.writerow([mode, roi.sum(), sizes.sum(), count-1, sizes.max(initial=0), *hist])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    args = p.parse_args()
    cv2.setNumThreads(2)
    with devices(args.folder, 1, [3, 13, 23]) as gpus:
        with (args.folder / "head.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow("mode cells right96 components largest peers0 peers1 peers2 peers3 peers4".split())
            head(args.clips, gpus, writer)
        with (args.folder / "boundaries.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow("case frame n mode cells flip speed delta_sum".split())
            boundaries(args.clips, gpus, writer)
