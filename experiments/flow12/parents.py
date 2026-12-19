"""Can neighboring parent vectors explain large errors in the last flow grid?"""

import argparse
import csv
import io
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from experiments.side11.bench import variants
from frayxel.model import atomic_write
from .motion import scene, truth


def nearby_errors(parent, target):
    """Errors in full pixels for the containing cell and best raw vector in its 3x3."""
    y, x = np.indices(target.shape[:2]) // 2
    center = np.linalg.norm(parent[y, x] - target, axis=-1)
    best = center.copy()
    for dy, dx in np.ndindex(3, 3):
        if (dy, dx) == (1, 1):
            continue
        candidate = parent[(y+dy-1).clip(0, parent.shape[0]-1), (x+dx-1).clip(0, parent.shape[1]-1)]
        np.minimum(best, np.linalg.norm(candidate - target, axis=-1), out=best)
    return center, best


def measure(gpu, count):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(("seed", "reverse", "area", "points", "miss", "center_hit", "neighbor_only", "uncovered"))
    for seed in range(27000, 27000+count):
        frames, masks, rotation, velocity = scene(seed)
        gpu.interpolate_batch(frames[0], frames[-1], 4)
        grid, parents = [flow_grid(gpu, frames[0].shape, i) for i in (1, 2)]
        for direction in (0, 1):
            axis = slice(2*direction, 2*direction+2)
            target, regions = truth(masks, rotation, velocity, direction)
            error = np.linalg.norm(grid[..., axis]-target, axis=-1)
            center, best = nearby_errors(parents[..., axis], target)
            for area, mask in regions.items():
                missed = mask & (error > 8)
                writer.writerow((seed, direction, area, mask.sum(), missed.sum(),
                                 (missed & (center <= 3)).sum(),
                                 (missed & (center > 3) & (best <= 3)).sum(),
                                 (missed & (best > 3)).sum()))
    return output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--count", type=int, default=16)
    args = parser.parse_args()
    cv2.setNumThreads(2)
    with variants(args.folder, args.adapter, ["base-probe"]) as devices:
        data = measure(devices["base-probe"], args.count)
    atomic_write(args.folder / f"parents-{args.adapter}.csv", data.encode())
