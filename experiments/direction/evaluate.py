"""Compare isolated-vector candidates against the stock v0.7.3 D3D11 flow grid."""
import argparse
import csv
import ctypes as ct
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.compare import window
from experiments.coverage.diagnose import flow_grid
from experiments.flow16.check import misses
from experiments.history.evaluate import clips, metrics
from experiments.history.sequence import recorded, yaw
from experiments.side11.bench import variants
from frayxel.sequences import contours


def configure(gpu, mode):
    fn = gpu.lib.fxDirection
    fn.argtypes = [ct.c_void_p, ct.c_uint, ct.c_uint]
    if fn(gpu.handle, *divmod(mode, 10)):
        raise RuntimeError(gpu.lib.fxLastError())


def outliers(grid):
    """Diagnostic only. A true thin moving object may also be an outlier."""
    # 5x5 median includes diagonals and a wider support than the four shader taps.
    med = cv2.medianBlur(grid, 5)
    v = grid[2:-2, 2:-2].reshape(-1, 2)
    m = med[2:-2, 2:-2].reshape(-1, 2)
    speed2 = (m*m).sum(axis=1)
    moving = (speed2 >= 16) & (speed2 < 1e6)
    flip = moving & ((v*m).sum(axis=1) < 0) & ((v*v).sum(axis=1) >= 4)
    spike = moving & (((v-m)**2).sum(axis=1) > np.maximum(64, 0.25*speed2))
    return tuple(np.count_nonzero(item) for item in (moving, flip, spike))


def cases(args):
    if args.split == "sequence":
        for fov in (85, 95):
            for i, (kind, frames, angle) in enumerate(yaw(fov)):
                if i:
                    yield f"yaw/{fov}/{i}", kind, frames, (angle, fov)
        for k, start, n in [(0, 50, 3), (1, 24, 4), (2, 288, 6)]:
            for i, (kind, frames, _) in enumerate(recorded(args.clips, k, start, n, 11)):
                if i:
                    yield f"{('gow','spider','skyrim')[k]}/{start+i*n}", kind, frames, None
    else:
        for tag, _, frames in clips(args.clips, args.rates, args.width, args.split):
            yield tag, "clip", frames, None


def evaluate(args, gpus, writer):
    writer.writerow(("case kind width n mode sse extra missing enter inner exit moving changed cells "
                     "vectors flip spike center center_bad side side_bad").split())
    for tag, kind, frames, geometry in cases(args):
        a, b = frames[0], frames[-1]
        n = len(frames)-1
        targets = window(frames)
        edges = [contours(im) for im in frames[1:-1]]
        for mode in [0, -1, *args.modes]:
            gpu = gpus["direction" if mode else "base"]
            if mode:
                configure(gpu, max(0, mode))
            out = gpu.interpolate_batch(a, b, n)
            grid = flow_grid(gpu, a.shape, 0)
            if not mode:
                ref, original = out, grid
            if mode == -1 or kind == "stop":
                np.testing.assert_array_equal(out, ref)
                np.testing.assert_array_equal(grid, original)
                if mode == -1:
                    continue
            changed = np.count_nonzero(np.any(out != ref, axis=-1))
            cells = np.count_nonzero(np.any(grid != original, axis=-1))
            geom = [""]*4 if not geometry else misses(grid, 4, a.shape[1], a.shape[0], *geometry)
            writer.writerow([tag, kind, a.shape[1], n, mode, *metrics(frames, targets, edges, out),
                             changed, cells, *outliers(grid), *geom])
        print(tag, n, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--split", choices=["screen", "check", "sequence"], default="screen")
    p.add_argument("--adapter", type=int, default=1)
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--rates", type=int, nargs="+", default=[3])
    p.add_argument("--modes", type=int, nargs="+", default=[1, 2, 3, 11, 12, 13, 21, 22, 23, 31, 32, 33])
    p.add_argument("--name", default="screen")
    args = p.parse_args()
    cv2.setNumThreads(3)
    with variants(args.folder, args.adapter, ["base", "direction"], False) as devices:
        with (args.folder / (args.name + ".csv")).open("w", newline="", buffering=1) as f:
            evaluate(args, devices, csv.writer(f))
