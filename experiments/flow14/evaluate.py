"""Reproduce dev14 on labelled translations, 1080p layers or local game windows."""

import argparse
import csv
import io
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.compare import shifted_scene, window
from experiments.coverage.diagnose import coverage, flow_grid, scene
from experiments.flow14.build import NAMES
from experiments.side11.bench import rgba, variants
from experiments.side11.evaluate import evaluate, report, score
from frayxel.model import atomic_write


CASES = ("fast", "cross", "slow", "still", "pan", "rotate")


def layers(seed, kind):
    """Move rigid shapes and a separate background over four equal time steps."""
    rng = np.random.default_rng(13690 + seed)
    w, h = 1920, 1080

    def texture():
        # The three maxima add up to 252, so uint8 accumulation is safe.
        return sum(cv2.resize(rng.integers(0, m, (h//n, w//n, 3), dtype=np.uint8), (w, h))
                   for n, m in ((3, 69), (9, 105), (47, 80)))

    bg, fg = texture(), texture()
    mask = np.zeros((h, w), np.uint8)
    for _ in range(18):
        rect = (*rng.integers([200, 120], [1550, 850]), *rng.integers([6, 30], [180, 220]))
        cv2.rectangle(mask, rect, 1, -1)
    cv2.circle(mask, (720, 540), 172, 1, -1)

    def shift(image, t, dx, dy, angle=0, zoom=0, interpolation=cv2.INTER_LINEAR):
        matrix = cv2.getRotationMatrix2D((w/2, h/2), angle*t, 1+zoom*t)
        matrix[:, 2] += [dx*t, dy*t]
        return cv2.warpAffine(image, matrix, (w, h), flags=interpolation, borderMode=cv2.BORDER_REFLECT_101)

    movie = []
    for i in range(5):
        t = i / 4
        if kind == "rotate":
            image = shift(bg, t, 2, 12, 4.2, 0.045)
        elif kind == "pan":
            image = shift(bg, t, 76, -24)
        else:
            dx, dy = {"slow": (11, 5), "fast": (115, 32), "cross": (-89, 65), "still": (0, 0)}[kind]
            image = shift(bg, t, -13, 6) if kind != "cross" else shift(bg, t, 42, -21)
            visible = shift(mask, t, dx, dy, interpolation=cv2.INTER_NEAREST).astype(bool)
            image[visible] = shift(fg, t, dx, dy)[visible]
        movie.append(image)
    return movie


def translations(gpus, fast):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(("case", "seed", "camera", "dx", "method", "sse", "wide", "thin"))
    for kind in ("fixed", "shift", "diagonal"):
        vertical = 2 if kind == "diagonal" else 0
        for seed in range(8):
            for camera in (0, -4):
                for speed in (5, 15):
                    frames, labels = (scene(3721+seed, camera, speed) if kind == "fixed" else
                                      shifted_scene(4800+seed, camera, speed, vertical))
                    for name, gpu in gpus.items():
                        prediction = gpu.interpolate_batch(frames[0], frames[-1], 4)
                        grid = flow_grid(gpu, frames[0].shape, int(fast))
                        hits = coverage(grid, labels, speed, int(fast), vertical)
                        sse = sum(round(cv2.norm(a[32:-32, 32:-32], b[32:-32, 32:-32], cv2.NORM_L2SQR))
                                  for a, b in zip(prediction, frames[1:4]))
                        writer.writerow((kind, seed, camera, speed*4, name, sse, *(h/n for _, h, n in hits)))
    return out.getvalue()


def quality(gpus, seeds):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(("case", "method", "sse", "edge", "pixels"))
    for kind in CASES:
        for seed in seeds:
            frames = layers(seed, kind)
            batch = window([np.ascontiguousarray(frame[48:-48, 48:-48]) for frame in frames])
            for name, gpu in gpus.items():
                prediction = gpu.interpolate_batch(frames[0], frames[-1], 4)
                writer.writerow((f"{kind}/{seed}", name, *score(batch, prediction[:, 48:-48, 48:-48])))
    return out.getvalue()


def timings(gpus, seed, rounds):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(("case", "n", "round", "method", "flow_ms", "fusion_ms"))
    names = list(gpus)
    for kind in ("fast", "still", "rotate"):
        frames = layers(seed, kind)
        a, b = [cv2.cvtColor(frame, cv2.COLOR_RGB2RGBA) for frame in (frames[0], frames[-1])]
        for n in (2, 4):
            dest = np.empty((n-1, *a.shape), np.uint8)
            samples = {name: [] for name in names}
            for i in range(-6, rounds):
                for j in range(len(names)):
                    name = names[(i+j) % len(names)]
                    flow, fusion = rgba(gpus[name], a, b, n, dest)
                    if i >= 0:
                        if min(flow, fusion) <= 0:
                            raise RuntimeError("Invalid GPU timestamps")
                        writer.writerow((kind, n, i, name, flow, fusion))
                        samples[name].append(flow+fusion)
            print(kind, n, {name: round(float(np.median(x)), 4) for name, x in samples.items()})
    return out.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--names", nargs="+", choices=NAMES, default=list(NAMES))
    parser.add_argument("--adapter", type=int, default=0)
    parser.add_argument("--shots", type=Path, help="Evaluate continuous game clips instead of synthetic data")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument("--rounds", type=int, default=24)
    args = parser.parse_args()
    if args.names[0] != "base" or len(args.names) != len(set(args.names)):
        parser.error("List base first and each method once")
    if args.start < 0 or min(args.count, args.rounds) < 1:
        parser.error("Expected nonnegative first seed and positive counts")
    cv2.setNumThreads(2)
    root = args.folder.resolve()
    for fast in (False, True):
        label = "fast" if fast else "standard"
        tag = f"{args.adapter}-{label}-{'-'.join(args.names)}"
        with variants(root, args.adapter, args.names, fast) as gpus:
            print(gpus["base"].adapter, label, flush=True)
            if args.shots:
                result = evaluate(gpus, args.shots, "sequence", by_phase=True)
                report(result)
                atomic_write(root / f"shots-{tag}.csv", result.encode())
                continue
            seeds = range(args.start, args.start+args.count)
            result = quality(gpus, seeds)
            report(result)
            atomic_write(root / f"layers-{tag}-{args.start}-{args.count}.csv", result.encode())
            atomic_write(root / f"motion-{tag}.csv", translations(gpus, fast).encode())
            times = timings(gpus, seeds[-1], args.rounds)
            atomic_write(root / f"time-{tag}-{seeds[-1]}-{args.rounds}.csv", times.encode())
