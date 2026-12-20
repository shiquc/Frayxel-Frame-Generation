"""Compare secondary motion proposals against the stock D3D11 output."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.confidence.recover import recover
from experiments.coverage.compare import window
from experiments.coverage.diagnose import flow_grid, scene
from experiments.history.evaluate import clips, metrics
from experiments.side11.bench import variants
from frayxel.sequences import contours


def bar(width=4, seed=31000):
    rng = np.random.default_rng(seed)
    gray = cv2.resize(rng.integers(28, 188, (90, 160), dtype=np.uint8), (640, 360))
    bg = np.stack((gray//2, gray*0.84, gray), axis=-1).astype(np.uint8)
    frames = []
    for i in range(5):
        x = 424-i*4-width//2
        frame = np.roll(bg, i*12, axis=1)
        frame[70:290, x:x+width] = (255, 202, 26)
        frames.append(frame)
    return frames


def cases(args):
    if args.split == "synthetic":
        for width in (1, 2, 4, 6, 8, 12, 16, 24):
            yield f"bar/{width}", bar(width)
        for camera, speed in [(12, -4), (-12, 4), (16, 4), (4, 4)]:
            for seed in range(5):
                frames, _ = scene(31000+seed, camera, speed)
                yield f"strips/{camera}/{speed}/{seed}", frames
    else:
        for tag, _, frames in clips(args.clips, args.rates, 1920, args.split):
            yield tag, frames


def run(args):
    cv2.setNumThreads(2)
    path = args.folder / f"trial-{args.split}-{args.adapter}.csv"
    with variants(args.folder, args.adapter, ["base"], False) as devices, path.open("w", newline="") as f:
        gpu = devices["base"]
        out = csv.writer(f, lineterminator="\n")
        out.writerow("case n method sse extra missing temporal changed better worse".split())
        for tag, frames in cases(args):
            a, b = frames[0], frames[-1]
            n = len(frames)-1
            base = gpu.interpolate_batch(a, b, n)
            grid = flow_grid(gpu, a.shape, 0)
            variants_out = (base, *recover(a, b, grid, base))
            targets = window(frames)
            edges = [contours(frame) for frame in frames[1:-1]]
            for name, values in zip(("base", "placed", "clean"), variants_out):
                sse, extra, missing, enter, inner, end, _ = metrics(frames, targets, edges, values)
                changed = better = worse = 0
                for ref, pred, truth in zip(base, values, frames[1:-1]):
                    delta = cv2.absdiff(ref, pred)
                    mask = cv2.bitwise_or(cv2.bitwise_or(delta[..., 0], delta[..., 1]), delta[..., 2])
                    changed += cv2.countNonZero(mask)
                    y, x = np.nonzero(mask)
                    if len(y):
                        original = cv2.absdiff(ref[y, x], truth[y, x]).sum(axis=1)
                        proposed = cv2.absdiff(pred[y, x], truth[y, x]).sum(axis=1)
                        better += (proposed < original).sum()
                        worse += (proposed > original).sum()
                out.writerow([tag, n, name, sse, extra, missing, enter+inner+end, changed, better, worse])
                if (tag, n) in (("gow/68", 3), ("bar/4", 4)):
                    key = tag.split("/")[0]
                    i = 1 if key == "bar" else 0
                    np.save(args.folder / f"{key}-{name}-{args.adapter}.npy", values[i])
            print(tag, n, flush=True)
            f.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("clips", type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--rates", type=int, nargs="+", default=[3, 4])
    parser.add_argument("--split", choices=["synthetic", "screen", "check"], default="screen")
    run(parser.parse_args())
