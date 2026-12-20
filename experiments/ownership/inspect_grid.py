"""Measure source coverage, output accuracy and the bar case without modifying the SDK."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.confidence.evaluate import BOXES
from experiments.confidence.trial import bar
from experiments.direction.validate import clips, devices, flow_grid, guards
from experiments.direction.continuity import head, boundaries

MODES = (31, 32, 33)


def locate(grid, pixels, level):
    """Nearest source cell for each pixel. Multiple pixels can share a cell."""
    y, x = pixels
    step = 4 << level
    return grid[y//step, x//step, :2]


def rod(gpus, writer):
    seq = bar()
    y, x = np.mgrid[70:290, 422:426]
    for mode, gpu in gpus.items():
        out = gpu.interpolate_batch(seq[0], seq[-1], 4)
        mid = out[1, 70:290, 414:418]
        hits = np.count_nonzero(np.all(mid == [255, 202, 26], axis=-1))
        for level in range(4, -1, -1):
            g = flow_grid(gpu, seq[0].shape, level)
            v = locate(g, (y, x), level)
            aligned = np.linalg.norm(v + [16, 0], axis=-1) <= 2
            bg = np.linalg.norm(v - [48, 0], axis=-1) <= 2
            writer.writerow([mode, level, aligned.size, aligned.sum(), bg.sum(), hits])


def regions(clips_root, gpus, writer):
    tag, _, frames = next(clips(clips_root, [3], 1920, "screen"))
    if tag != "gow/68":
        raise ValueError(tag)
    for mode, gpu in gpus.items():
        out = gpu.interpolate_batch(frames[0], frames[-1], 3)
        for i, pred in enumerate(out, 1):
            for name, (x, y, w, h) in BOXES.items():
                roi = np.s_[y:y+h, x:x+w]
                diff = cv2.absdiff(pred[roi], frames[i][roi])
                writer.writerow([mode, i, name, w*h, diff.sum(), (diff.max(axis=2) > 32).sum()])


def inspect(folder, clips_root, adapter, sequence=True):
    with devices(folder, adapter, MODES) as gpus:
        guards(gpus)
        tasks = [
            ("head", "mode cells right96 components largest peers0 peers1 peers2 peers3 peers4", head),
            ("regions", "mode step box pixels abs_rgb bad32", regions),
            ("boundaries", "case frame n mode cells flip speed delta_sum", boundaries),
        ]
        for name, header, measure in tasks:
            if name == "boundaries" and not sequence:
                continue
            with (folder / f"{name}-{adapter}.csv").open("w", newline="") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(header.split())
                measure(clips_root, gpus, writer)
        with (folder / f"rod-{adapter}.csv").open("w", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow("mode level pixels foreground background exact_mid".split())
            rod(gpus, writer)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    p.add_argument("--skip-sequence", action="store_true")
    args = p.parse_args()
    cv2.setNumThreads(2)
    inspect(args.folder, args.clips, args.adapter, not args.skip_sequence)
