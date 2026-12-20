"""Check whether candidate colors can explain an erroneous 4x midpoint pixel."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import scene, regions
from experiments.occlusion.evaluate import sample
from experiments.side11.bench import variants
from frayxel.sequences import contours


def feasible(left, right, target, tol=32):
    """Intersect the allowed RGB intervals for one scalar lerp weight in [0,1]."""
    delta = right-left
    shift = target-left
    safe = np.where(delta == 0, 1, delta)
    a, b = (shift-tol)/safe, (shift+tol)/safe
    low = np.where(delta == 0, 0, np.minimum(a, b)).max(axis=1)
    high = np.where(delta == 0, 1, np.maximum(a, b)).min(axis=1)
    constant_ok = ((delta != 0) | (np.abs(shift) <= tol)).all(axis=1)
    return constant_ok & (np.maximum(0, low) <= np.minimum(1, high))


def inspect(devices, tag, frames, masks, writer):
    a, target, b = frames[0], frames[2], frames[4]
    base = devices["base"].interpolate_batch(a, b, 4)[1]
    probe = devices["probe"]
    np.testing.assert_array_equal(probe.interpolate_batch(a, b, 4)[1], base)
    if masks is None:
        edge, band = contours(target)
        image, covered = contours(base)
        masks = {"extra": (image != 0) & (band == 0), "missing": (edge != 0) & (covered == 0)}
    bad = cv2.inRange(cv2.absdiff(base, target), (0, 0, 0), (32, 32, 32)) == 0
    for key, mask in masks.items():
        ids = np.flatnonzero(mask & bad)
        if not len(ids):
            continue
        if len(ids) > 65536:
            ids = np.random.default_rng(72).choice(ids, 65536, replace=False)
        features, colors = probe.samples(a, b, ids)
        truth = target.reshape(-1, 3)[ids].astype(np.float32)
        initial = features[:, :, :3]*255
        fixed = colors[:, :2]*255
        values = []
        for pair in (initial, fixed):
            hit = np.abs(pair-truth[:, None]).max(axis=2) <= 32
            possible = feasible(pair[:, 0], pair[:, 1], truth)
            values.extend([hit.any(axis=1).sum(), possible.sum()])
        raw_hit = (np.abs(colors[:, 2]*255-truth).max(axis=1) <= 32).sum()
        writer.writerow([tag, a.shape[1], key, mask.sum(), (mask & bad).sum(), len(ids), *values, raw_hit])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("clips", type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    args = parser.parse_args()
    cv2.setNumThreads(3)
    with variants(args.folder, args.adapter, ["base", "probe"], False) as devices, (
        args.folder / f"probe-{args.adapter}.csv"
    ).open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("case width region pixels bad32 sampled initial_hit initial_lerp fixed_hit fixed_lerp raw".split())
        for tag, frames in sample(args.clips):
            if len(frames) == 5:
                inspect(devices, tag, frames, None, writer)
        for seed in range(7250, 7254):
            for camera in (0, -4):
                for speed in (4, 12, 24):
                    frames, labels = scene(seed, camera, speed)
                    inspect(devices, f"{seed}/{camera}/{speed}", frames, regions(labels, camera, 2), writer)
