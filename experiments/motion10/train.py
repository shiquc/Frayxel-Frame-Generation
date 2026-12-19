"""Generate layered synthetic training data. No external footage is accepted."""

import argparse
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from experiments.motion9.model import load
from frayxel.gpu import D3D11
from .gate import EARLY, candidates, fit, preview, save, savings


def scene(seed):
    """Planar camera motion behind crossing textured foreground objects."""
    rng = np.random.default_rng(seed)
    w, h = 448, 256
    images = []
    grid = np.float32([[0, 0], [w-1, 0], [0, h-1], [w-1, h-1]])
    movement = rng.uniform(-20, 20, (4, 2)) + rng.uniform(-22, 22, 2)
    if seed % 3 == 0:
        movement[:] = 0
    tex = rng.integers(10, 245, (86, 150, 3), dtype=np.uint8)
    bg = cv2.resize(tex, (w, h))
    if seed % 2:
        period = rng.integers(10, 40)
        bg[:, w//3:] = bg[:, np.arange(w-w//3) % period]
    for t in np.linspace(0, 1, 5):
        matrix = cv2.getPerspectiveTransform(grid, (grid+t*movement).astype(np.float32))
        images.append(cv2.warpPerspective(bg, matrix, (w, h), borderMode=cv2.BORDER_REFLECT_101))
    center = rng.integers([135, 87], [w-135, h-87])
    for layer in range(4):
        width = int(rng.integers(6, 20) if layer % 2 else rng.integers(42, 104))
        height = int(rng.integers(50, 115))
        tex = rng.integers(0, 256, (height//3, width//3, 3), dtype=np.uint8)
        tile = cv2.resize(tex, (width, height))
        if layer == 2:
            tile = tile[:, np.arange(width) % (width//3)]
        anchor = center if layer < 2 else rng.integers([110, 84], [w-110, h-84])
        velocity = rng.uniform(-60, 60, 2)
        if layer < 2:
            velocity[0] = (-1)**layer * rng.uniform(48, 100)
        for i, image in enumerate(images):
            x, y = anchor + (i/4-.5)*velocity - np.array([width, height])/2
            u, v = np.floor([x, y]).astype(int)
            offset = np.float32([[1, 0, x-u], [0, 1, y-v]])
            patch = cv2.warpAffine(tile, offset, (width, height), borderMode=cv2.BORDER_REPLICATE)
            top, bottom = max(0, v), min(h, v+height)
            image[top:bottom, u:u+width] = patch[top-v:bottom-v]
    return images


def train(output, motion, gpus, count):
    if not 1 <= count <= 2000:
        raise ValueError("Training seeds must stay in [20000, 22000)")
    features, labels = [], []
    for seed in range(20000, 20000+count):
        frames = scene(seed)
        gpu = gpus[(seed//2) % 2]
        level = int(gpu.half_flow)
        a, b = frames[0], frames[-1]
        base = gpu.interpolate_batch(a, b, 4)
        field = flow_grid(gpu, a.shape, level)
        pairs, residual, context = candidates(a, b, field, 4 << level, motion)
        edits, x = preview(a, b, base, pairs, residual, context)
        features.append(x)
        labels.append(savings(base, frames[1:4], edits, len(x)))
    x, y = np.concatenate(features), np.concatenate(labels)
    print(f"{count} clips, {len(y)} trajectories, {sum(y>0)} positive, {sum(y<0)} negative", flush=True)
    for key, data in (("early", x[:, :EARLY]), ("full", x)):
        model = fit(data, y)
        print(key, sum(p.size for p in model.values()), "parameters")
        save(output / f"{key}.npz", model)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("motion", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--count", type=int, default=320)
    parser.add_argument("--adapter", type=int, default=-1)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    with D3D11(args.adapter) as full, D3D11(args.adapter, performance=True, half_flow=True) as half:
        train(args.output, load(args.motion, "grid"), (full, half), args.count)
