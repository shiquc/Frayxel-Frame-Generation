"""Screen both probes independently on the same standard SDR inputs."""
import argparse
import csv
from itertools import islice
from pathlib import Path

import cv2
import numpy as np

from experiments.trajectory.check import clips, endpoints, games, guards, hand_test, objects, rgba, variants
from experiments.history.evaluate import contours, metrics, window


def rotation(gpus, root, writer):
    writer.writerow("group case width n method sse extra missing temporal".split())
    for tag, _, frames in clips(root, [4], 1920, "check"):
        for rotated in (False, True):
            seq = [cv2.rotate(f, cv2.ROTATE_90_CLOCKWISE) for f in frames] if rotated else frames
            a, b, out = endpoints(seq)
            targets = window(seq)
            edges = [contours(im) for im in seq[1:-1]]
            for name, gpu in gpus.items():
                rgba(gpu, a, b, 4, out)
                stats = metrics(seq, targets, edges, np.ascontiguousarray(out[..., :3]))
                writer.writerow(["rotated" if rotated else "original", tag, a.shape[1], 4, name,
                                 *stats[:3], sum(stats[3:6])])


def chroma(gpus, writer):
    """Different hues with nearly identical mean luma. Keep spatial texture."""
    writer.writerow("seed shift contrast method foreground edge full".split())
    for seed in (89, 162, 217):
        rng = np.random.default_rng(seed)
        bg, fg = [cv2.resize(rng.integers(-36, 37, (180, 320), dtype=np.int16), (1280, 720))
                  for _ in range(2)]
        for shift in (24, 72, 144):
            for contrast in (0, 30):
                frames, boxes = [], []
                for i in range(5):
                    x = 412 + i * shift // 4
                    box = np.s_[200:520, x:x+160]
                    frame = np.roll(bg, -4*i, axis=1)[..., None] + [70, 145, 130]
                    frame[box] = fg[200:520, 412:572, None] + [176, 92, 125] + np.int16(contrast)
                    frames.append(frame.astype(np.uint8))
                    boxes.append(box)
                a, b, out = endpoints(frames)
                for name, gpu in gpus.items():
                    rgba(gpu, a, b, 4, out)
                    front = edge = full = 0
                    for pred, truth, box in zip(out, frames[1:], boxes[1:]):
                        err = cv2.absdiff(pred[..., :3], truth)
                        roi = err[box]
                        front += int(roi.sum())
                        edge += int(roi.sum()-roi[8:-8, 8:-8].sum())
                        full += int(err.sum())
                    writer.writerow([seed, shift, contrast, name, front, edge, full])


def pans(gpus, writer):
    writer.writerow("seed dx dy method sse_center sse_full".split())
    for seed in (85, 117):
        rng = np.random.default_rng(seed)
        def layer(h, w):
            return cv2.resize(rng.integers(0, 256, (h, w, 3), np.uint8), (2560, 1720))
        scene = cv2.addWeighted(layer(43, 64), .6, layer(215, 320), .4, 0)
        for dx, dy in [(192, 0), (-224, 0), (0, 192), (0, -224), (192, 192),
                       (224, -224), (-208, 208), (208, 0), (0, 208), (224, 112), (-84, 212), (32, 24)]:
            frames = []
            for i in range(5):
                x, y = 320-i*dx//4, 320-i*dy//4
                frames.append(scene[y:y+1080, x:x+1920].copy())
            a, b, out = endpoints(frames)
            for name, gpu in gpus.items():
                rgba(gpu, a, b, 4, out)
                center = full = 0
                for frame, truth in zip(out, frames[1:-1]):
                    err = cv2.absdiff(frame[..., :3], truth)
                    center += int(cv2.norm(err[240:-240, 240:-240], cv2.NORM_L2SQR))
                    full += int(cv2.norm(err, cv2.NORM_L2SQR))
                writer.writerow([seed, dx, dy, name, center, full])


def sources(root, active):
    if active:
        rng = np.random.default_rng(85)
        def layer(h, w):
            return cv2.resize(rng.integers(0, 256, (h, w, 3), np.uint8), (2560, 1720))
        scene = cv2.addWeighted(layer(43, 64), .6, layer(215, 320), .4, 0)
        for dx, dy in [(0, 192), (192, 192), (192, 0)]:
            yield f"pan/{dx}/{dy}", [scene[320-i*dy//4:1400-i*dy//4, 320-i*dx//4:2240-i*dx//4]
                                      for i in range(5)]
        return
    for width, rates in [(1920, [2, 4]), (3840, [2])]:
        for tag, _, frames in islice(clips(root, rates, width, "screen"), 2*len(rates)):
            yield tag, frames


def timing(gpus, root, writer, active=False):
    writer.writerow("case width n round method flow fusion".split())
    names = list(gpus)
    for tag, frames in sources(root, active):
        a, b, out = endpoints(frames)
        n = len(frames)-1
        for i in range(-6, 24):
            for j in range(len(names)):
                name = names[(i+j) % len(names)]
                t = rgba(gpus[name], a, b, n, out)
                if not all(0 < v < 10000 for v in t):
                    raise ValueError(t)
                if i >= 0:
                    writer.writerow([tag, a.shape[1], n, i, name, *t])


def check(folder, root, adapter, tests, guard):
    dest = folder / "results" / ("guard" if guard else "")
    dest.mkdir(exist_ok=True, parents=True)
    names = ["base", "guard"] if guard else ["base", "color", "axis"]
    with variants(folder, adapter, names, False) as gpus:
        guards(gpus)
        for test in tests:
            print(adapter, test, flush=True)
            with (dest / f"{test}-{adapter}.csv").open("w", newline="", buffering=1) as f:
                writer = csv.writer(f, lineterminator="\n")
                if test == "hand":
                    writer.writerow("method adapter fast width seed axis step shift blur expected found iou aligned dx dy digits_mae palm_mae".split())
                    for name, gpu in gpus.items():
                        class Rows:
                            def writerow(self, row):
                                writer.writerow([name, *row])
                        hand_test(gpu, Rows(), adapter, 0)
                elif test in ("pans", "objects", "chroma"):
                    {"pans": pans, "objects": objects, "chroma": chroma}[test](gpus, writer)
                elif test == "active":
                    timing(gpus, root, writer, True)
                else:
                    {"games": games, "timing": timing, "rotation": rotation}[test](gpus, root, writer)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    tests = ["games", "objects", "pans", "hand", "chroma", "rotation", "timing", "active"]
    p.add_argument("--guard", action="store_true")
    p.add_argument("--tests", nargs="+", choices=tests, default=tests)
    p.add_argument("--adapters", type=int, nargs="+", default=[1, 0])
    args = p.parse_args()
    cv2.setNumThreads(2)
    for adapter in args.adapters:
        check(args.folder, args.clips, adapter, args.tests, args.guard)
