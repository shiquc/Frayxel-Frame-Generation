"""Check the cheaper in-composer alternative separately from offline track recovery."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.confidence.evaluate import BOXES
from experiments.confidence.trial import bar
from experiments.coverage.compare import window
from experiments.coverage.diagnose import flow_grid
from experiments.history.evaluate import clips, metrics
from experiments.side11.bench import rgba, variants
from frayxel.sequences import contours


def measure(gpus, args):
    with (args.folder / f"timing-{args.adapter}.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("case n round method flow fusion".split())
        for case, _, frames in clips(args.clips, [3, 4], 1920, "screen"):
            if case not in ("gow/68", "spider/36", "skyrim/304"):
                continue
            a, b = [cv2.cvtColor(im, cv2.COLOR_RGB2RGBA) for im in (frames[0], frames[-1])]
            n = len(frames)-1
            out = np.empty((n-1, *a.shape), np.uint8)
            names = list(gpus)
            for i in range(-8, 32):
                names.reverse()
                for key in names:
                    times = rgba(gpus[key], a, b, n, out)
                    if min(times) <= 0:
                        raise ValueError("Invalid GPU timestamps")
                    if i >= 0:
                        writer.writerow((case, n, i, key, *times))
            f.flush()


def evaluate(gpus, args):
    with (args.folder / f"gpu-{args.adapter}.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("case n method sse extra missing temporal head shoulder axe".split())
        for case, _, frames in clips(args.clips, [3, 4], 1920, "all"):
            a, b = frames[0], frames[-1]
            n = len(frames)-1
            targets = window(frames)
            edges = [contours(im) for im in frames[1:-1]]
            for method, gpu in gpus.items():
                result = gpu.interpolate_batch(a, b, n)
                sse, extra, missing, *rest = metrics(frames, targets, edges, result)
                boxes = []
                if case == "gow/68" and n == 3:
                    np.save(args.folder / f"gow-{method}-{args.adapter}.npy", result[0])
                    for x, y, w, h in BOXES.values():
                        p = np.s_[y:y+h, x:x+w]
                        boxes.append(round(np.mean([cv2.absdiff(im[p], gt[p]).mean()
                                                    for im, gt in zip(result, frames[1:-1])]), 5))
                writer.writerow([case, n, method, sse, extra, missing, sum(rest[:3]), *(boxes or [""]*3)])
            grids = [flow_grid(gpu, a.shape, 0) for gpu in gpus.values()]
            if not np.array_equal(*grids):
                raise RuntimeError("Flow changed")
            f.flush()
    seq = bar()
    for name, gpu in gpus.items():
        mid = gpu.interpolate_batch(seq[0], seq[-1], 4)[1]
        print(name, "bar", np.all(mid[70:290, 414:418] == (255, 202, 26), axis=2).sum())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    p.add_argument("--timing", action="store_true")
    args = p.parse_args()
    cv2.setNumThreads(2)
    with variants(args.folder, args.adapter, ["base", "alternate"], False) as devices:
        (measure if args.timing else evaluate)(devices, args)
