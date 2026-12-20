"""Compare grid coverage with the *rendered* positions of narrow features."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import scene, flow_grid
from experiments.hud.game import overlay
from experiments.occlusion.detail import evaluate as details
from experiments.occlusion.evaluate import sample, score
from experiments.side11.bench import variants


def sequence(seed, speed, camera, mode):
    if mode not in ("fixed", "offset", "diagonal", "opposite"):
        raise ValueError(mode)
    frames, labels = scene(seed, camera, speed)
    dy = 2 if mode == "diagonal" else 0
    dx = -speed if mode == "opposite" else speed
    if mode == "opposite":
        # Move the strip left from its last position. Restore the same
        # scrolling background where the original strip would have been.
        texture = frames[0][70:290, 420:428].copy()
        bg = cv2.resize(np.random.default_rng(seed).integers(20, 236, (90, 160, 3), dtype=np.uint8),
                        (640, 360), interpolation=cv2.INTER_LINEAR)
        for i, (frame, mask) in enumerate(zip(frames, labels)):
            old = mask == 2
            frame[old] = np.roll(bg, camera*i, axis=1)[old]
            mask[old] = 0
            start = 420 + (4-i)*speed
            frame[70:290, start:start+8] = texture
            mask[70:290, start:start+8] = 2
    if mode != "fixed":
        for seq in (frames, labels):
            for i in range(5):
                seq[i] = np.roll(seq[i], (i*dy, seed % 8), axis=(0, 1))
    return frames, labels, np.array([4*dx, 4*dy])


def hits(grid, labels, level, layer, delta):
    hit = total = 0
    step = 4 << level
    for k, idx, sign in ((0, 0, 1), (4, 2, -1)):
        y, x = np.where(labels[k] == layer)
        v = grid[y//step, x//step, idx:idx+2]
        hit += np.count_nonzero(np.sum((v-sign*delta)**2, axis=1) <= 4)
        total += len(y)
    return hit, total


def stationary(grid, mask):
    # All four bilinear neighbours zero in both directions means the
    # inverse warp cannot leave p. No assumptions about nearest-cell ties.
    y, x = np.where(mask)
    ix, iy = (x-2)//4, (y-2)//4
    block = grid[iy[:, None]+[0, 0, 1, 1], ix[:, None]+[0, 1, 0, 1]]
    return np.count_nonzero((block == 0).all(axis=(1, 2)))


def measure(devices, folder, adapter):
    with (folder / f"grid-{adapter}.csv").open("w", newline="") as grids, (
        folder / f"output-{adapter}.csv"
    ).open("w", newline="") as outputs:
        gw, ow = csv.writer(grids), csv.writer(outputs)
        gw.writerow("mode seed speed camera method level layer hits total".split())
        ow.writerow("mode seed speed camera method step area pixels abs_rgb stationary same_as_base".split())
        for mode in ("fixed", "offset", "diagonal", "opposite"):
            seeds = range(7250, 7254) if mode == "fixed" else range(7304, 7312)
            for seed in seeds:
                for speed in (4, 12, 24):
                    for camera in (0, -4):
                        frames, labels, delta = sequence(seed, speed, camera, mode)
                        for name, gpu in devices.items():
                            key = (mode, seed, speed, camera, name)
                            out = gpu.interpolate_batch(frames[0], frames[-1], 4)
                            if name == "base":
                                baseline = out
                            for level in (range(4, -1, -1) if mode == "fixed" else (0,)):
                                grid = flow_grid(gpu, frames[0].shape, level)
                                for layer in (1, 2):
                                    d = delta if layer == 2 else np.array([4*speed, delta[1]])
                                    gw.writerow((*key, level, layer, *hits(grid, labels, level, layer, d)))
                            for i, image in enumerate(out, 1):
                                error = cv2.absdiff(image, frames[i])
                                for layer in (1, 2):
                                    mask = labels[i] == layer
                                    still = stationary(grid, mask) if layer == 2 else 0
                                    same = (image[mask] == baseline[i-1][mask]).all(axis=1).sum()
                                    ow.writerow((*key, i, layer, mask.sum(), error[mask].sum(), still, same))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    p.add_argument("--names", nargs="+", default=["carry", "span"])
    args = p.parse_args()
    cv2.setNumThreads(3)
    with variants(args.folder, args.adapter, ["base", *args.names], False) as devices:
        measure(devices, args.folder, args.adapter)
        details(devices, args.folder / f"detail-{args.adapter}.csv")
        score(devices, sample(args.clips), args.folder / f"clips-{args.adapter}.csv")
        overlay(devices, sample(args.clips), args.folder / f"hud-{args.adapter}.csv")
