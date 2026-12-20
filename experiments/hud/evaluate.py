"""Score each overlay separately, including regions where nothing should be locked."""
import argparse
import csv
from contextlib import contextmanager
from pathlib import Path

import cv2
import numpy as np

from experiments.side11.bench import variants as open_variants, rgba

H, W = 1080, 1920


@contextmanager
def variants(root, adapter, names, fast):
    # Use the baseline DLL's own source, even after the SDK shader changes.
    if not names or names[0] != "base" or len(set(names)) != len(names) or "dev19" in names:
        raise ValueError("Expected base first and distinct candidate names")
    with open_variants(root, adapter, ["dev19", *names[1:]], fast) as devices:
        yield {name: devices["dev19" if name == "base" else name] for name in names}


def scene(seed, shift, n):
    rng = np.random.default_rng(1900 + seed)
    width = W + abs(shift)
    bg = cv2.resize(rng.integers(15, 200, (68, 128, 3), dtype=np.uint8),
                    (width, H), interpolation=cv2.INTER_CUBIC)
    xs = [max(0, -shift) + shift*i//n for i in range(n+1)]
    # A repeating fence aligns in both inputs but moves in the true in-betweens.
    for y, period in ((120, abs(shift)), (220, 47)):
        mask = np.arange(width) % period < 3
        bg[y:y+60, mask] = (255, 40, 10)
    bg[326:430, 920:924] = (40, 255, 10)
    frames = [bg[:, x:x+W].copy() for x in xs]
    areas = {}

    def area(name, y, x, alpha, color, visible=None):
        h, w = alpha.shape
        roi = np.s_[y:y+h, x:x+w]
        areas[name] = roi, alpha > 0
        if name == "subtitle":
            areas["text_core"] = roi, alpha == 255
            areas["text_edge"] = roi, (alpha > 0) & (alpha < 255)
        weight = alpha[..., None].astype(np.float32) / 255
        for i, frame in enumerate(frames):
            if visible is None or visible(i):
                frame[roi] = np.rint((1-weight)*frame[roi] + weight*color).astype(np.uint8)

    cross = np.zeros((68, 68), np.uint8)
    cross[32:36, :] = cross[:, 32:36] = 255
    for i, (name, color) in enumerate((("green", (0, 255, 0)), ("cyan", (0, 255, 255)),
                                       ("red", (255, 0, 0)), ("white", (255, 255, 255)))):
        area(name, 506, 926 + i*210, cross, color)
    area("fade_out", 506, 296, cross, (255, 0, 0), lambda i: i*2 <= n)
    area("fade_in", 506, 506, cross, (255, 0, 0), lambda i: i*2 > n)
    text = np.zeros((90, 900), np.uint8)
    cv2.putText(text, "FRAME  03 / 24    HUD", (18, 65), cv2.FONT_HERSHEY_SIMPLEX,
                1.9, 255, 3, cv2.LINE_AA)
    area("subtitle", 850, 510, text, (255, 207, 20))
    area("translucent", 720, 510, np.rint(text*0.65).astype(np.uint8), (255, 207, 20))
    area("health", 630, 160, np.full((12, 330), 255, np.uint8), (230, 36, 54))
    for name, y, height in (("repeat", 120, 60), ("fence", 220, 60), ("moving", 326, 104)):
        roi = np.s_[y:y+height, 150:1770]
        areas[name] = roi, np.any([f[roi][..., 0 if name != "moving" else 1] == 255 for f in frames], axis=0)
    areas["halo"] = np.s_[476:604, 896:1024], np.pad(cross == 0, 30, constant_values=True)
    return frames, areas


def measure(gpus, frames, areas, writer, case):
    n = len(frames) - 1
    for name, gpu in gpus.items():
        result = gpu.interpolate_batch(frames[0], frames[-1], n)
        if name == "base":
            baseline = result
        for step, image in enumerate(result, 1):
            for tag, (roi, mask) in areas.items():
                rgb = image[roi][mask]
                error = np.abs(rgb.astype(np.int16) - frames[step][roi][mask])
                delta = rgb != baseline[step-1][roi][mask]
                writer.writerow((*case, n, name, step, tag, len(rgb), error.sum(),
                                 (error.max(axis=1) > 32).sum(), delta.any(axis=1).sum()))


def evaluate(gpus, path, seeds, multipliers):
    with path.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow("seed shift n method step area pixels abs_rgb bad32 changed".split())
        for seed in range(seeds):
            for shift in (24, 96, -96):
                for n in multipliers:
                    frames, areas = scene(seed, shift, n)
                    measure(gpus, frames, areas, writer, (seed, shift))
                    file.flush()


def timing(gpus, path, rounds, sources):
    names = list(gpus)
    with path.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow("case n round method flow fusion".split())
        frames, _ = scene(1, 96, 3)
        pairs = [("hud", [cv2.cvtColor(frames[i], cv2.COLOR_RGB2RGBA) for i in (0, -1)])]
        for source in sources:
            pairs.append((source.stem, np.fromfile(source, np.uint8).reshape(2, H, W, 4)))
        for tag, (left, right) in pairs:
            for n in (2, 3, 4):
                output = np.empty((n-1, H, W, 4), np.uint8)
                for i in range(-8, rounds):
                    offset = i % len(names)
                    for name in names[offset:] + names[:offset]:
                        flow, fusion = rgba(gpus[name], left, right, n, output)
                        if i >= 0:
                            if min(flow, fusion) <= 0:
                                raise RuntimeError("Invalid timestamps")
                            writer.writerow((tag, n, i, name, flow, fusion))
                file.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--names", nargs="+", default=["sdk"])
    parser.add_argument("--rounds", type=int, default=0)
    parser.add_argument("--pairs", type=Path, nargs="*", default=[])
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--multipliers", type=int, choices=(2, 3, 4), nargs="+", default=[2, 3, 4])
    args = parser.parse_args()
    cv2.setNumThreads(2)
    mode = "fast" if args.fast else "standard"
    label = f"{args.adapter}-{mode}-{'-'.join(args.names)}.csv"
    with variants(args.folder, args.adapter, ["base", *args.names], args.fast) as devices:
        if args.rounds:
            timing(devices, args.folder / ("timing-" + label), args.rounds, args.pairs)
        else:
            evaluate(devices, args.folder / ("quality-" + label), args.seeds, args.multipliers)
