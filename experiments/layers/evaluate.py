"""3x camera and independently translating foreground diagnostics for D3D11."""
import argparse
import csv
from itertools import chain
from pathlib import Path

import cv2
import numpy as np

from experiments.flow15.evaluate import evaluate, rapid_sweep, scene, synthetic
from experiments.flow16.check import layered, misses
from experiments.coverage.diagnose import flow_grid
from experiments.flow17.evaluate import clips
from experiments.flow18.evaluate import additional
from experiments.occlusion.evaluate import score
from experiments.side11.bench import variants


def crossing(frames, seed, angle, fov):
    """A rigid object whose horizontal velocity matches the local camera pan."""
    h, w = frames[0].shape[:2]
    center = w // 5 if seed % 2 else 4 * w // 5
    focal = w / (2 * np.tan(np.radians(fov / 2)))
    drift = -np.radians(angle) * (focal + (center - w/2)**2/focal)
    step = round(drift/3)
    rng = np.random.default_rng(seed)
    ph, pw = h // 4, w // 9
    patch = cv2.resize(rng.integers(15, 236, (ph//2, pw//2, 3), np.uint8), (pw, ph))
    yy, xx = np.indices((ph, pw))
    fingers = (yy < ph//3) & (xx % 34 < 14)
    body = yy >= ph//3
    mask = fingers | body
    masks = []
    for i, frame in enumerate(frames):
        x = center - pw//2 - (3*step)//2 + i*step
        y = (h-ph)//2
        if x < 0 or x+pw > w:
            raise ValueError("Object clipped")
        roi = np.s_[y:y+ph, x:x+pw]
        frame[roi][mask] = patch[mask]
        masks.append((roi, body, fingers))
    return masks


def squared(a, b):
    return round(cv2.norm(a, b, cv2.NORM_L2SQR))


def geometry(devices, path, width):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("seed fov angle method center center_bad side side_bad yaw object body fingers total".split())
        for seed, fov in enumerate((80, 90, 100), 16000):
            for angle in (1, -3, 5, -6, 6):
                frames = scene(seed, "yaw", angle, fov, width)
                h, w = frames[0].shape[:2]
                rows = {}
                for name, gpu in devices.items():
                    pred = gpu.interpolate_batch(frames[0], frames[-1], 3)
                    grid = flow_grid(gpu, frames[0].shape, 0)
                    rows[name] = [*misses(grid, 4, w, h, angle, fov),
                                  sum(squared(im, frames[i]) for i, im in enumerate(pred, 1))]
                old = [im.copy() for im in frames]
                masks = layered(old, seed)
                for name, gpu in devices.items():
                    pred = gpu.interpolate_batch(old[0], old[-1], 3)
                    rows[name].append(sum(squared(im[masks[i]], old[i][masks[i]])
                                          for i, im in enumerate(pred, 1)))
                pieces = crossing(frames, seed, angle, fov)
                for name, gpu in devices.items():
                    pred = gpu.interpolate_batch(frames[0], frames[-1], 3)
                    body = tip = total = 0
                    for i, im in enumerate(pred, 1):
                        roi, palm, fingers = pieces[i]
                        body += squared(im[roi][palm], frames[i][roi][palm])
                        tip += squared(im[roi][fingers], frames[i][roi][fingers])
                        total += squared(im, frames[i])
                    writer.writerow([seed, fov, angle, name, *rows[name], body, tip, total])
                stream.flush()


def recorded(root):
    for tag, frames in chain(clips(root), additional(root)):
        if len(frames) == 4:
            yield tag, frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("clips", type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--names", nargs="+", default=["grid", "split"])
    parser.add_argument("--geometry-only", action="store_true")
    args = parser.parse_args()
    cv2.setNumThreads(3)
    label = f"{args.width}-{args.adapter}-{'-'.join(args.names)}.csv"
    with variants(args.folder, args.adapter, ["base", *args.names], False) as gpus:
        geometry(gpus, args.folder / ("geometry-"+label), args.width)
        if not args.geometry_only:
            evaluate([gpus], rapid_sweep(args.width), args.folder / ("rapid-"+label))
            evaluate([gpus], synthetic(args.width), args.folder / ("standard-"+label))
            score(gpus, recorded(args.clips), args.folder / f"recorded-{args.adapter}-{'-'.join(args.names)}.csv")
