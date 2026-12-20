"""Track all fixed stroke pixels including those missed by the v0.7.1 HUD detector."""
import argparse
import csv
from pathlib import Path

import numpy as np

from experiments.hud.evaluate import scene
from experiments.side11.bench import variants
from experiments.visibility.build import NAMES


def measure(gpus, writer):
    frames, areas = scene(7, -96, 3)
    a, b = frames[0], frames[-1]
    for n in (2, 3, 4):
        for name, gpu in gpus.items():
            images = gpu.interpolate_batch(a, b, n)
            if name == "base":
                ref = images
            for key in ("red", "green", "cyan", "white"):
                roi, mask = areas[key]
                target = a[roi][mask].astype(np.int16)
                for i, image in enumerate(images):
                    actual = image[roi][mask].astype(np.int16)
                    original = ref[i][roi][mask]
                    delta = np.abs(actual - original).max(1)
                    error = np.abs(actual - target)
                    before = np.abs(original - target).sum(1)
                    after = error.sum(1)
                    writer.writerow((n, name, key, i+1, len(delta), (delta > 0).sum(), delta.max(),
                                     (after < before).sum(), (after > before).sum(), error.sum(),
                                     ((after > 0) & (before == 0)).sum()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    args = p.parse_args()
    path = args.folder / f"strokes-{args.adapter}.csv"
    with variants(args.folder, args.adapter, ("base", *NAMES), False) as gpus, path.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow("n method area step pixels changed max_delta better worse abs_rgb lost_exact".split())
        measure(gpus, out)
