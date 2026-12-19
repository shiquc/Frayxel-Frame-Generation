"""Procedural layered clips with exact velocities and visibility for training."""

import argparse
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from frayxel.gpu import D3D11
from .model import fit, grid_points, propose, save


def clip(seed, diagonal=False):
    rng = np.random.default_rng(seed)
    h, w = 224, 384
    images = [np.zeros((h, w, 3), np.uint8) for _ in range(5)]
    labels = [np.zeros((h, w), np.uint8) for _ in range(5)]
    velocities = []
    for layer in range(5):
        if not layer:
            width, height = w, h
            origin = np.zeros(2)
            delta = rng.uniform(-10, 10, 2) if rng.random() < .6 else np.zeros(2)
        else:
            width = rng.integers(6, 16) if layer % 2 else rng.integers(35, 88)
            height = rng.integers(42, 104)
            center = rng.uniform([64, 66], [w-64, h-66])
            delta = rng.uniform(-52, 52, 2)
            if diagonal:
                delta = np.sign(delta)*rng.uniform(12, 52, 2)
            elif rng.random() < .25:
                delta[rng.integers(2)] = 0
            origin = center - .5*(np.array([width, height])+delta)
        # Mix exact and fractional translations. No layer annotations enter inference.
        if seed % 4 == 0:
            delta = np.rint(delta/4)*4
        velocities.append(delta)
        scale = rng.integers(2, 6)
        raw = rng.integers(12, 244, (height//scale+1, width//scale+1, 3), dtype=np.uint8)
        texture = cv2.resize(raw, (width, height), interpolation=cv2.INTER_LINEAR)
        if layer and rng.random() < .2:
            texture[:, width//2:2*(width//2)] = texture[:, :width//2]
        for i in range(5):
            x, y = origin + delta*i/4
            transform = np.float32([[1, 0, x], [0, 1, y]])
            warped = cv2.warpAffine(texture, transform, (w, h), borderMode=cv2.BORDER_REFLECT_101)
            if not layer:
                images[i] = warped
            else:
                xx, yy = np.rint([x, y]).astype(int)
                box = np.s_[max(0, yy):yy+height, max(0, xx):xx+width]
                images[i][box] = warped[box]
                labels[i][box] = layer
    return images, labels, np.float32(velocities)


def targets(pairs, labels, velocities):
    left, right = pairs[:, :2], pairs[:, 2:]
    ids = labels[0][left[:, 1], left[:, 0]]
    motion = velocities[ids]
    residual = motion - (right-left)
    valid = (np.max(abs(residual), axis=1) <= 1) & (labels[-1][right[:, 1], right[:, 0]] == ids)
    h, w = labels[0].shape
    for i in range(1, 5):
        x, y = np.rint(left+motion*i/4).astype(int).T
        valid &= (x >= 0) & (x < w) & (y >= 0) & (y < h)
        valid &= labels[i][y.clip(0, h-1), x.clip(0, w-1)] == ids
    return np.column_stack((valid, np.where(valid[:, None], residual, 0))).astype(np.float32)


def train(path, count=320, gpus=()):
    if not 1 <= count <= 5000:
        raise ValueError("Training seeds must stay in [9000, 14000)")
    samples, truth = [], []
    for seed in range(9000, 9000+count):
        frames, labels, velocity = clip(seed)
        a, b = frames[0], frames[-1]
        if gpus:
            gpu = gpus[(seed//4) % len(gpus)]
            gpu.interpolate_batch(a, b, 4)
            level = int(gpu.half_flow)
            pairs, features = grid_points(a, b, flow_grid(gpu, a.shape, level), 4 << level)
        else:
            pairs, features = propose(a, b)
        samples.append(features)
        truth.append(targets(pairs, labels, velocity))
    x, y = np.concatenate(samples), np.concatenate(truth)
    print(f"{len(x)} pairs from {count} clips, {int(y[:,0].sum())} positives", flush=True)
    params = fit(x, y)
    save(path, params, "grid" if gpus else "points")
    print(f"{sum(v.size for v in params.values())} weights saved to {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--count", type=int, default=320)
    parser.add_argument("--grid", action="store_true")
    parser.add_argument("--adapter", type=int, default=-1)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    if args.grid:
        with D3D11(args.adapter) as full, D3D11(args.adapter, performance=True, half_flow=True) as half:
            train(args.model, args.count, (full, half))
    else:
        train(args.model, args.count)
