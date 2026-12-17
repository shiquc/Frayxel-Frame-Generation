"""Held-out synthetic motion with exact layer geometry, never used to fit the gates."""
import argparse
import csv
from pathlib import Path

import cv2 as cv
import numpy as np

from frayxel.gpu import D3D11
from .sparse import compose, propose, weights


def render(seed, half, layered):
    """Frame features shift right by half per step. Background shifts left in layered mode."""
    rng = np.random.default_rng(seed)
    bg = cv.resize(rng.integers(256, size=(72, 160, 3), dtype=np.uint8),
                   (640, 288), interpolation=cv.INTER_CUBIC)
    sprite = cv.resize(rng.integers(256, size=(32, 40, 3), dtype=np.uint8),
                       (160, 128), interpolation=cv.INTER_CUBIC)
    images = []
    for t in (-1, 0, 1):
        x = 80 + t * (4 if layered else -half)
        image = bg[:, x:x+480].copy()
        if layered:
            u = 160 + t*half
            image[80:208, u:u+160] = sprite
        images.append(image)
    return images


def run(folder, output):
    risk, gate = [dict(np.load(folder / f"{name}.npz")) for name in ("risk", "gate")]
    with D3D11(luma8=True) as gpu, output.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["layers", "half", "seed", "tiles", "has1", "has2", "flow", "one", "two", "pixels"])
        for layered in [False, True]:
            for half in (1, 8, 16, 24, 40, 64):
                for seed in range(48000, 48006):
                    a, y, b = render(seed, half, layered)
                    base = gpu.interpolate(a, b, flow_only=True)
                    data = propose(a, b, base, risk)
                    out = [compose(base, data, weights(data, gate, n)) for n in (1, 2)]
                    valid = data["support"] > .05
                    match = (np.linalg.norm(data["fields"] - [half, 0], axis=2) <= 1) & valid
                    # Score the foreground only, or the common interior in a pan.
                    roi = np.s_[80:208, 160:320] if layered else np.s_[16:-16, 64:-64]
                    errors = [cv.norm(im[roi], y[roi], cv.NORM_L1) for im in [base, *out]]
                    writer.writerow([1 + int(layered), half, seed, len(valid), match[:, 0].sum(),
                                     match.any(1).sum(), *errors, y[roi].size])
                print(layered, half, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cv.setNumThreads(2)
    run(args.folder, args.output)
