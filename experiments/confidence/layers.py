"""Check where a risk map fires with known foreground and visibility masks."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.confidence.evaluate import render, select, signals
from experiments.coverage.diagnose import regions, scene
from experiments.side11.bench import variants


def run(folder, adapter):
    cv2.setNumThreads(2)
    with variants(folder, adapter, ["base", "confidence"], False) as gpus:
        with (folder / f"layers-{adapter}.csv").open("w", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow("camera object signal region pixels selected bad hit_bad".split())
            for camera, speed in [(12, -4), (-12, 4), (16, 4), (4, 4)]:
                sums = {}
                for seed in range(5):
                    frames, ids = scene(31000+seed, camera, speed)
                    pred, probe = render(gpus, frames[0], frames[-1], 4)
                    for i, rgb in enumerate(probe, 1):
                        masks = regions(ids, camera, i)
                        bad = cv2.absdiff(pred[i-1], frames[i]).max(axis=2) > 32
                        for name, score in signals(rgb).items():
                            weight = cv2.resize(select(score), bad.shape[::-1], interpolation=cv2.INTER_NEAREST)
                            for region, mask in masks.items():
                                errors = mask & bad
                                sums.setdefault((name, region), np.zeros(4))[:] += (
                                    mask.sum(), weight[mask].sum(), errors.sum(), weight[errors].sum())
                for key, values in sums.items():
                    writer.writerow([camera, speed, *key, *values.round(3)])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    args = p.parse_args()
    run(args.folder, args.adapter)
