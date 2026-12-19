"""Compare the outer flow grid and independently moving foreground at 3x."""

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from experiments.flow15.evaluate import scene, project
from experiments.side11.bench import variants


def misses(grid, step, w, h, degrees, fov):
    """Both directions. Keep grid centres and projected matches inside both images."""
    y, x = np.indices(grid.shape[:2], dtype=np.float32)
    x = (x + 0.5) * step - w/2
    y = (y + 0.5) * step - h/2
    focal = w / (2*np.tan(np.radians(fov/2)))
    result = np.zeros(4, np.int64)
    for start, sign in ((0, -1), (2, 1)):
        u, v = project(x, y, focal, np.radians(sign * degrees))
        valid = ((np.maximum(abs(x), abs(u)) < w/2 - 8) &
                 (np.maximum(abs(y), abs(v)) < h/2 - 8))
        err = np.hypot(u-x-grid[..., start], v-y-grid[..., start+1])
        for i, band in enumerate((abs(x) < w/8, abs(x) > 3*w/8)):
            mask = valid & band
            result[2*i] += np.count_nonzero(mask)
            result[2*i+1] += np.count_nonzero(mask & (err > 2))
    return result


def layered(frames, seed):
    """A textured object moving independently across the left correction band."""
    h, w = frames[0].shape[:2]
    patch = np.random.default_rng(seed).integers(0, 256, (h//3, w//8, 3), dtype=np.uint8)
    masks = []
    for i, frame in enumerate(frames):
        x = w//14 + i * (w//80)
        y = h//3
        frame[y:y+h//3, x:x+w//8] = patch
        masks.append(np.s_[y:y+h//3, x:x+w//8])
    return masks


def check(root, adapter, names):
    with (root / f"grid-{adapter}.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("fast", "method", "seed", "fov", "angle", "center", "center_bad",
                         "side", "side_bad", "sse", "object_sse", "layered_sse"))
        for fast in (0, 1):
            with variants(root, adapter, names, bool(fast)) as devices:
                for seed, fov in enumerate((80, 90, 100), 16000):
                    for angle in (1, -3, 5, -6, 6):
                        frames = scene(seed, "yaw", angle, fov, 1920)
                        h, w = frames[0].shape[:2]
                        rows = {}
                        for name, gpu in devices.items():
                            dst = gpu.interpolate_batch(frames[0], frames[-1], 3)
                            grid = flow_grid(gpu, frames[0].shape, fast)
                            sse = sum(cv2.norm(dst[i], frames[i+1], cv2.NORM_L2SQR) for i in range(2))
                            rows[name] = [*misses(grid, 4 << fast, w, h, angle, fov), int(sse)]
                        masks = layered(frames, seed)
                        for name, gpu in devices.items():
                            dst = gpu.interpolate_batch(frames[0], frames[-1], 3)
                            obj = sum(cv2.norm(dst[i][masks[i+1]], frames[i+1][masks[i+1]],
                                               cv2.NORM_L2SQR) for i in range(2))
                            total = sum(cv2.norm(dst[i], frames[i+1], cv2.NORM_L2SQR) for i in range(2))
                            writer.writerow((fast, name, seed, fov, angle, *rows[name], int(obj), int(total)))
                        f.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--names", nargs="+", default=["base", "reuse", "grid"])
    args = parser.parse_args()
    cv2.setNumThreads(2)
    check(args.folder, args.adapter, args.names)
