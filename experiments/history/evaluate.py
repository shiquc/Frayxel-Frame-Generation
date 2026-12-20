"""History candidate screen on consecutive, equally spaced P, A and B inputs."""
import argparse
import csv
import ctypes as ct
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.compare import window
from experiments.coverage.diagnose import flow_grid
from experiments.side11.bench import variants
from frayxel.sequences import contour_counts, contours, masked_l1

SOURCES = [
    ("gow", "frayxel-v04-motion-20261213/17.mp4", [68, 64, 48, 78]),
    ("spider", "frayxel-v04-independent-20261213/1.mp4", [36, 80, 42, 208]),
    ("skyrim", "frayxel-gameplay-ab-20261213/clips/skyrim.mp4", [304, 432, 312, 440]),
    ("football", "frayxel-v04-motion-20261213/14.mp4", [476, 492]),
    ("stranger", "frayxel-v04-independent-20261213/2.mp4", [32, 160]),
    ("hunter", "frayxel-v04-independent-20261213/3.mp4", [24, 400]),
    ("wwe", "frayxel-v04-independent-20261213/7.mp4", [416, 428]),
]
HEADER = "case width n mode sse extra missing enter inner exit moving changed cells head shoulder hand".split()


def configure(gpu, mode):
    fn = gpu.lib.fxHistory
    fn.argtypes = [ct.c_void_p, ct.c_uint, ct.c_uint]
    if fn(gpu.handle, *divmod(mode, 10)):
        raise ValueError(mode)


def clips(root, rates, width, split):
    for tag, path, starts in SOURCES:
        cap = cv2.VideoCapture(str(root / path))
        try:
            if not cap.isOpened():
                raise FileNotFoundError(path)
            if cap.get(cv2.CAP_PROP_FRAME_WIDTH) < width:
                continue
            for j, start in enumerate(starts):
                if split == "screen" and j or split == "check" and not j:
                    continue
                radius = max(rates)
                cap.set(cv2.CAP_PROP_POS_FRAMES, start - radius)
                seq = []
                for _ in range(2*radius + 1):
                    ok, im = cap.read()
                    if not ok:
                        raise ValueError((tag, start))
                    crop = im[:im.shape[1]*9//16]
                    rgb = cv2.resize(crop, (width, width*9//16), interpolation=cv2.INTER_AREA)
                    seq.append(cv2.cvtColor(rgb, cv2.COLOR_BGR2RGB))
                for n in rates:
                    yield f"{tag}/{start}", seq[radius-n], seq[radius:radius+n+1]
        finally:
            cap.release()


def metrics(frames, targets, edges, out):
    zero = np.zeros_like(frames[0], dtype=np.int16)
    prev = zero
    sse = extra = missing = moving = 0
    transition = [0, 0, 0]
    for i, (_, truth, mask) in enumerate(targets[1:], 1):
        if i == len(frames)-1:
            residual = zero
        else:
            residual = cv2.subtract(out[i-1], truth, dtype=cv2.CV_16S)
            sse += round(cv2.norm(residual, cv2.NORM_L2SQR))
            a, b, _ = contour_counts(out[i-1], edges[i-1])
            extra += a
            missing += b
        moving += cv2.countNonZero(mask)
        transition[0 if i == 1 else 2 if i == len(frames)-1 else 1] += int(masked_l1(residual, prev, mask))
        prev = residual
    return [sse, extra, missing, *transition, moving]


def evaluate(gpus, cases, path, modes):
    base, gpu = gpus["base"], gpus["history"]
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        for tag, past, frames in cases:
            a, b = frames[0], frames[-1]
            n = len(frames)-1
            targets = window(frames)
            edges = [contours(im) for im in frames[1:-1]]
            ref = base.interpolate_batch(a, b, n)
            grid = flow_grid(base, a.shape, 0)
            for mode in [0, 20, *modes]:
                if mode:
                    configure(gpu, mode)
                    gpu.interpolate_batch(past, a, 2)
                    out = gpu.interpolate_next(b, n)
                    cells = np.count_nonzero(np.any(grid != flow_grid(gpu, a.shape, 0), axis=2))
                else:
                    out, cells = ref, 0
                changed = np.count_nonzero(np.any(out != ref, axis=-1))
                if mode == 20 and not changed and not cells:
                    continue
                regions = [""] * 3
                if tag == "gow/68" and a.shape[1] == 1920:
                    for k, (x, y) in enumerate([(438, 258), (469, 397), (668, 728)]):
                        roi = np.s_[y:y+128, x:x+128]
                        regions[k] = sum(cv2.norm(im[roi], truth[roi], cv2.NORM_L1)
                                         for im, truth in zip(out, frames[1:-1]))
                writer.writerow([tag, a.shape[1], n, mode, *metrics(frames, targets, edges, out),
                                 changed, cells, *regions])
            print(tag, n, flush=True)
            f.flush()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--split", choices=["screen", "check", "all"], default="screen")
    p.add_argument("--adapter", type=int, default=1)
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--rates", type=int, nargs="+", default=[3])
    p.add_argument("--modes", type=int, nargs="+", default=[21, 22, 23, 31, 32, 33])
    p.add_argument("--name", default="screen")
    args = p.parse_args()
    cv2.setNumThreads(3)
    with variants(args.folder, args.adapter, ["base", "history"], False) as devices:
        evaluate(devices, clips(args.clips, args.rates, args.width, args.split),
                 args.folder / (args.name + ".csv"), args.modes)
