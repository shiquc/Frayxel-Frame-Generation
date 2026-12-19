"""Offline grid statistics. This synchronous probe is not used by the SDK."""

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from experiments.flow17.evaluate import clips, configure, pans
from experiments.side11.bench import variants


def statistics(grid, shape, step=4):
    """Full-pixel flow in both directions. Exclude off-screen endpoints from the cycle test."""
    h, w = shape[:2]
    if np.all(grid[0, 0] == 16384 * (step // 4)):
        return True, None, None, None
    y, x = np.indices(grid.shape[:2], dtype=np.float32)
    x = np.minimum((x+0.5)*step-0.5, w-1)
    y = np.minimum((y+0.5)*step-0.5, h-1)
    total = valid = failed = 0
    for i, j in ((0, 2), (2, 0)):
        dx, dy = grid[..., i], grid[..., i+1]
        u, v = x+dx, y+dy
        inside = (u >= 0) & (v >= 0) & (u <= w-1) & (v <= h-1)
        back = cv2.remap(grid[..., j:j+2], (u+0.5)/step-0.5, (v+0.5)/step-0.5,
                         cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        speed = np.hypot(dx, dy)
        error = np.hypot(dx + back[..., 0], dy + back[..., 1])
        total += speed.sum(dtype=np.float64)
        valid += np.count_nonzero(inside)
        failed += np.count_nonzero(inside & (error > 2 + 0.05*speed))
    return False, total/(2*x.size), failed/valid if valid else None, 1-valid/(2*x.size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--clips", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(2)
    label = "clips" if args.clips else "pans"
    with variants(args.folder, args.adapter, ("base", "wide", "relative"), False) as devices:
        configure(devices)
        with (args.folder / f"diagnose-{label}-{args.adapter}.csv").open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(("case", "width", "n", "method", "cut", "motion_px", "inconsistent", "outside"))
            for case, frames in (clips(args.clips) if args.clips else pans(1920)):
                a, b = frames[0], frames[-1]
                n = len(frames)-1
                for name, gpu in devices.items():
                    gpu.interpolate_batch(a, b, n)
                    grid = flow_grid(gpu, a.shape, 0)
                    writer.writerow((case, a.shape[1], n, name, *statistics(grid, a.shape)))
