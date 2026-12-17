"""Offline evaluation. Only this module and fit.py use reference midpoints."""
import argparse
import csv
from pathlib import Path
import time

import cv2 as cv
import numpy as np

from frayxel.data import triplets
from frayxel.gpu import D3D11
from frayxel.sequences import contour_counts, contours
from .sparse import compose, gather, propose, weights
from .motion import correspondences


def best_discrete(data, target):
    """Choose base, a single endpoint or an equal pair per cell using the label."""
    residual = (data["old"]-gather(target, data["xy"])) * data["inside"][..., None]
    change = data["delta"]
    best = np.square(residual).sum((1, 2))
    initial = best.sum(dtype=np.float64)
    for i in (0, 2):
        for delta in (change[:, i], change[:, i+1], .5*(change[:, i]+change[:, i+1])):
            err = np.square(np.rint(data["old"]+delta)-data["old"]+residual).sum((1, 2))
            best = np.minimum(best, err)
        yield initial-best.sum(dtype=np.float64)


def evaluate(stream, gpu, risk, gate, dest, fraction=.1):
    with dest.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["group", "key", "method", "sse", "channels", "extra", "missing", "edges",
                         "matches", "tiles", "first", "second", "saved1", "saved2", "cpu_ms"])
        for i, (group, key, a, y, b, expected) in enumerate(stream):
            base = gpu.interpolate(a, b, flow_only=True)
            original = cv.norm(base, y, cv.NORM_L2SQR)
            if expected is not None and abs(original-expected) >= 2:
                raise ValueError(f"Baseline changed at {key}")
            ref = contours(y)
            start = time.perf_counter()
            matches = correspondences(a, b)
            data = propose(a, b, base, risk, fraction, matches=matches)
            two = compose(base, data, weights(data, gate))
            elapsed = (time.perf_counter()-start)*1000
            one = compose(base, data, weights(data, gate, 1))
            other = propose(a, b, base, risk, fraction, by_change=True, matches=matches)
            diff = compose(base, other, weights(other, gate))
            for name, image, row in (("flow", base, None), ("one", one, None),
                                     ("two", two, data), ("diff", diff, other)):
                detail = []
                if row is not None:
                    detail = [len(matches), len(row["ids"]), *(row["support"] > .05).sum(0),
                              *best_discrete(row, y), round(elapsed, 3) if name == "two" else ""]
                writer.writerow([group, key, name, round(cv.norm(image, y, cv.NORM_L2SQR)),
                                 y.size, *contour_counts(image, ref), *detail])
            file.flush()
            if i % 10 == 0:
                print(i, group, key, len(matches), round(elapsed, 2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("models", type=Path)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--fraction", type=float, default=.1)
    args = parser.parse_args()
    cv.setNumThreads(2)
    inputs = (("user", key, a, y, b, None) for key, a, y, b in triplets(args.root))
    with D3D11(luma8=True) as gpu, np.load(args.models/"risk.npz") as risk, np.load(args.models/"gate.npz") as gate:
        evaluate(inputs, gpu, dict(risk), dict(gate), args.csv, args.fraction)
