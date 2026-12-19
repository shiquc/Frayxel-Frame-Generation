"""Compare embedded D3D11 motion variants on dev7 scenes and five-frame windows."""

import argparse
import csv
import math
import os
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from frayxel.batch_benchmark import windows
from frayxel.batch_sequence import frame_errors, moving_edges
from frayxel.gpu import D3D11
from frayxel.sequences import contours
from experiments.coverage.diagnose import scene, coverage, flow_grid, project


def subtiles(a, b, grid, source, step):
    # Only consider newly detected motions. Require a distinctive, changed
    # 2x2 interior in both endpoints instead of a whole 4x4 or 8x8 block.
    h, w = a.shape[:2]
    motion = grid[..., :2]
    length = np.max(abs(motion), axis=2)
    y, x = np.nonzero((length >= step) & (np.max(abs(motion-source[..., :2]), axis=2) > 2))
    dx, dy = np.rint(motion[y, x]).astype(int).T
    p, q = 2*np.indices((step//2, step//2)).reshape(2, -1)
    ax, ay = step*x[:, None]+q, step*y[:, None]+p
    bx, by = ax+dx[:, None], ay+dy[:, None]
    valid = (ax+1 < w) & (ay+1 < h) & (bx >= 0) & (by >= 0) & (bx+1 < w) & (by+1 < h)
    x, y, u, v = [k[valid] for k in (ax, ay, bx, by)]
    p, q = np.indices((2, 2)).reshape(2, -1)
    first = a[y[:, None]+p, x[:, None]+q].astype(np.int16)
    last = b[v[:, None]+p, u[:, None]+q]
    keep = ((np.max(abs(first-last), axis=(1, 2)) <= 2) &
            (np.max(np.ptp(first, axis=1), axis=1) >= 12) &
            (np.mean(abs(first-b[y[:, None]+p, x[:, None]+q]), axis=(1, 2)) >= 16) &
            (np.mean(abs(first-a[v[:, None]+p, u[:, None]+q]), axis=(1, 2)) >= 16))
    return x[keep], y[keep], u[keep], v[keep]


def outputs(gpus, frames):
    a, b = frames[0], frames[-1]
    for name, gpu in gpus.items():
        pred = gpu.interpolate_batch(a, b, 4)
        grid = flow_grid(gpu, a.shape, int(gpu.half_flow))
        yield name, pred, grid
        if name == "base":
            original, source = pred, grid
            continue
        if name == "parent":
            continue
        step = 8 if gpu.half_flow else 4
        matches = both_directions(a, b, grid, source, step)
        yield name+"-project", project(a, b, matches, 2, original), grid


def both_directions(a, b, grid, source, step):
    forward = subtiles(a, b, grid, source, step)
    u, v, x, y = subtiles(b, a, grid[..., 2:], source[..., 2:], step)
    # Convert B->A into A->B, then count a corroborated pair only once.
    pairs = np.concatenate((forward, (x, y, u, v)), axis=1)
    return np.unique(pairs.T, axis=0).T


def window(frames):
    result = [(0, frames[0], None)]
    previous = contours(frames[0])[1]
    for i, image in enumerate(frames[1:], 1):
        current, mask = moving_edges(frames[i-1], image, previous)
        result.append((i, image, mask))
        previous = current
    return result


def shifted_scene(seed, camera, speed, vertical):
    frames, labels = scene(seed, camera, speed)
    for seq in (frames, labels):
        for i, image in enumerate(seq):
            seq[i] = np.roll(image, (vertical*i, seed % 8), axis=(0, 1))
    return frames, labels


def measure(gpus, out, shots, seeds, limit, stress=None):
    layer = int(gpus["base"].half_flow)
    writer = csv.writer(out)
    writer.writerow(("variant", "case", "region", "sse", "edge_l1", "hits", "pixels"))
    first = 3721 if stress is None else 4800
    vertical = 2 if stress == "diagonal" else 0
    for seed in range(first, first+seeds):
        for camera in (0, -4):
            for speed in (5, 15):
                frames, labels = (scene(seed, camera, speed) if stress is None
                                  else shifted_scene(seed, camera, speed, vertical))
                for name, pred, grid in outputs(gpus, frames):
                    case = f"{seed}/{camera}/{speed}"
                    for tag, hits, pixels in coverage(grid, labels, speed, layer, vertical):
                        idx = 1 if tag == "wide" else 2
                        sse = sum(cv2.norm(cv2.absdiff(pred[i-1], frames[i])[labels[i] == idx],
                                           cv2.NORM_L2SQR) for i in (1, 2, 3))
                        writer.writerow((name, case, tag, round(sse), 0, hits, pixels))
                    total = sum(cv2.norm(pred[i-1, 32:-32, 32:-32], frames[i][32:-32, 32:-32],
                                         cv2.NORM_L2SQR) for i in (1, 2, 3))
                    writer.writerow((name, case, "synthetic", round(total), 0, 0, 0))
    if shots:
        for case, frames in windows(shots, limit):
            batch = window(frames)
            for name, pred, grid in outputs(gpus, frames):
                rows = list(frame_errors(batch, pred))
                writer.writerow((name, case, "shots", sum(r[8] for r in rows),
                                 sum(r[5] for r in rows), 0, sum(r[4] for r in rows)))


def report(path):
    with path.open() as source:
        rows = list(csv.DictReader(source))
    for tag in ("wide", "thin", "synthetic", "shots"):
        ref = None
        for name in dict.fromkeys(r["variant"] for r in rows):
            data = np.array([[int(r[k]) for k in ("sse", "edge_l1", "hits", "pixels")]
                             for r in rows if r["variant"] == name and r["region"] == tag])
            if not data.size:
                continue
            if ref is None:
                ref = data
            sse, error, hits, pixels = data.sum(axis=0)
            diff = data[:, 0] - ref[:, 0]
            old = ref[:, 0].sum()
            db = 0.0 if old == sse else 10*math.log10(old/sse) if old and sse else (math.inf if old else -math.inf)
            print(f"{name} {tag} {db:+.5f} dB {sum(diff<0)}/{sum(diff>0)}/{sum(diff==0)}",
                  f"edge {error/(3*pixels):.5f}" if tag == "shots" and pixels else
                  f"hits {100*hits/pixels:.3f}%" if pixels else "")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("names", nargs="+", choices=("base", "parent", "axis", "verify"))
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--seeds", type=int, default=8)
    parser.add_argument("--performance", action="store_true")
    parser.add_argument("--stress", choices=("shifted", "diagonal"))
    args = parser.parse_args()
    if min(args.seeds, args.limit) < 1:
        parser.error("Use positive counts")
    if args.names[0] != "base" or len(set(args.names)) != len(args.names):
        parser.error("Start with base and list each variant once")
    root = args.folder.resolve()
    with ExitStack() as stack:
        gpus = {}
        for name in args.names:
            fast = args.performance
            shader = None if fast or name == "base" else root / f"{name}-source.hlsl"
            with patch.dict(os.environ, FRAYXEL_DLL=str(root / f"{name}.dll")):
                gpu = stack.enter_context(D3D11(args.adapter, shader=shader, performance=fast, half_flow=fast))
            if not gpu.embedded_shaders:
                raise RuntimeError(f"{name} shader source doesn't match DLL")
            gpus[name] = gpu
        suffix = args.stress or "both"
        result = root / ("-".join(args.names) + ("-fast" if fast else "") + f"-{suffix}.csv")
        with result.open("w", newline="") as file:
            measure(gpus, file, args.shots, args.seeds, args.limit, args.stress)
        report(result)
