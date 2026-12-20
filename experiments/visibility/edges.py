"""Separate the two sides of synthetic silhouettes and localize 3x recording errors."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.flow15.evaluate import scene
from experiments.flow17.evaluate import read_windows
from experiments.layers.evaluate import crossing
from experiments.layers.track import POINTS
from experiments.side11.bench import variants
from experiments.visibility.build import NAMES


def bands(mask, radius):
    kernel = np.ones((2*radius+1, 2*radius+1), np.uint8)
    fg = mask.astype(np.uint8)
    inner = cv2.erode(fg, kernel) == 0
    outer = cv2.dilate(fg, kernel) != 0
    return {"inside": mask & inner, "outside": ~mask & outer}


def synthetic(width):
    for seed, fov in enumerate((80, 90, 100), 16000):
        for angle in (-6, 6):
            frames = scene(seed, "yaw", angle, fov, width)
            pieces = crossing(frames, seed, angle, fov)
            areas = []
            for roi, palm, tips in pieces[1:3]:
                mask = np.zeros(frames[0].shape[:2], bool)
                mask[roi] = palm | tips
                areas.append(bands(mask, round(width / 640)))
            yield f"yaw/{fov}/{angle}", frames, areas


def recording(root):
    for tag, frames in read_windows(root, [("gow", "frayxel-v04-motion-20261213/17.mp4", [68])]):
        if len(frames) != 4:
            continue
        scale = frames[0].shape[1] / 800
        boxes = {}
        for name in ("head", "hand", "shoulder"):
            x, y = POINTS[name]
            # Fixed nearby boxes include moving background, especially at the shoulder.
            boxes[name] = np.s_[round((y-32)*scale):round((y+32)*scale),
                                round((x-40)*scale):round((x+40)*scale)]
        yield tag, frames, [boxes, boxes]


def measure(gpus, cases, writer):
    for label, frames, areas in cases:
        for name, gpu in gpus.items():
            out = gpu.interpolate_batch(frames[0], frames[-1], 3)
            for i, masks in enumerate(areas, 1):
                for region, mask in masks.items():
                    diff = cv2.absdiff(out[i-1][mask], frames[i][mask]).reshape(-1, 3)
                    writer.writerow((label, frames[0].shape[1], i, name, region, len(diff),
                                     diff.sum(), (diff.max(axis=1) > 32).sum()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    p.add_argument("--names", nargs="+", default=NAMES)
    args = p.parse_args()
    cv2.setNumThreads(2)
    path = args.folder / f"edges-{args.adapter}-{'-'.join(args.names)}.csv"
    with variants(args.folder, args.adapter, ["base", *args.names], False) as gpus, path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow("case width step method region pixels abs_rgb bad32".split())
        for w in (1920, 2560):
            measure(gpus, synthetic(w), writer)
        measure(gpus, recording(args.clips), writer)
