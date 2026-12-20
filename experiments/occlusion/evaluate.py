"""Score native v0.7.1 and isolated composition trials against held-out frames."""
import argparse
import csv
from itertools import chain
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.compare import window
from experiments.coverage.diagnose import scene, regions
from experiments.flow17.evaluate import clips, read_windows
from experiments.flow18.evaluate import additional
from experiments.hud.game import overlay
from experiments.side11.bench import variants
from frayxel.batch_sequence import frame_errors
from frayxel.sequences import contour_counts, contours


def score(devices, shots, path):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("case width n method step sse extra missing truth_edges temporal moving_pixels".split())
        for tag, frames in shots:
            n = len(frames)-1
            targets = window(frames)
            edges = [contours(im) for im in frames[1:-1]]
            for name, gpu in devices.items():
                out = gpu.interpolate_batch(frames[0], frames[-1], n)
                for row in frame_errors(targets, out):
                    i = row[2]
                    counts = contour_counts(out[i-1], edges[i-1]) if i < n else (0, 0, 0)
                    writer.writerow((tag, frames[0].shape[1], n, name, i, row[8], *counts, row[5], row[4]))
            stream.flush()


def synthetic(devices, path):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("seed camera speed method step region pixels abs_rgb".split())
        for seed in range(7250, 7254):
            for camera in (0, -4):
                for speed in (4, 12, 24):
                    frames, labels = scene(seed, camera, speed)
                    masks = [regions(labels, camera, t) for t in (1, 2, 3)]
                    for name, gpu in devices.items():
                        result = gpu.interpolate_batch(frames[0], frames[-1], 4)
                        for i, image in enumerate(result, 1):
                            error = cv2.absdiff(image, frames[i])
                            for tag, mask in masks[i-1].items():
                                writer.writerow((seed, camera, speed, name, i, tag,
                                                 mask.sum(), error[mask].sum()))


def sample(folder):
    shots = read_windows(folder, [
        ("gow", "frayxel-v04-motion-20261213/17.mp4", [64, 68]),
        ("spider", "frayxel-v04-independent-20261213/1.mp4", [24, 42]),
        ("skyrim", "frayxel-gameplay-ab-20261213/clips/skyrim.mp4", [304]),
        ("wwe", "frayxel-v04-independent-20261213/7.mp4", [416]),
    ])
    for tag, frames in shots:
        if len(frames) in (4, 5):
            yield tag, frames


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    p.add_argument("--names", nargs="+", default=["bias", "smooth"])
    p.add_argument("--all", action="store_true")
    args = p.parse_args()
    cv2.setNumThreads(3)
    label = f"{args.adapter}-{'-'.join(args.names)}.csv"
    with variants(args.folder, args.adapter, ["base", *args.names], False) as gpus:
        if args.all:
            score(gpus, chain(clips(args.clips), additional(args.clips)), args.folder / ("full-"+label))
        else:
            synthetic(gpus, args.folder / ("layers-"+label))
            score(gpus, sample(args.clips), args.folder / ("sample-"+label))
            overlay(gpus, sample(args.clips), args.folder / ("hud-"+label))
