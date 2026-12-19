"""Check last-level EPE on known rotation and moving foreground boundaries."""

import argparse
import csv
import io
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from experiments.side11.bench import variants
from frayxel.model import atomic_write


def scene(seed):
    """Five 960x540 views of a rotating plane behind a rigid translating foreground."""
    w, h = 960, 540
    rng = np.random.default_rng(seed)
    back, front = [cv2.resize(rng.integers(0, 256, (180, 320, 3), dtype=np.uint8),
                              (w, h)) for _ in range(2)]
    center = (w/2, h/2)
    theta = rng.uniform(1, 4) * (-1 if seed % 2 else 1)
    camera = rng.uniform(-12, 12, 2)
    velocity = rng.uniform(-60, 60, 2)
    ids = np.zeros((h, w), np.uint8)
    ids[135:405, 250:420] = 1
    ids[100:440, 630:646] = 1
    frames = []
    masks = []
    for t in np.linspace(0, 1, 5):
        rotation = cv2.getRotationMatrix2D(center, t*theta, 1)
        rotation[:, 2] += t*camera
        move = np.column_stack((np.eye(2), t*velocity))
        mask = cv2.warpAffine(ids, move, (w, h), flags=cv2.INTER_NEAREST)
        bg = cv2.warpAffine(back, rotation, (w, h), borderMode=cv2.BORDER_REFLECT_101)
        fg = cv2.warpAffine(front, move, (w, h))
        frames.append(np.where(mask[..., None] > 0, fg, bg))
        masks.append(mask)
    return frames, masks, rotation, velocity


def truth(masks, rotation, velocity, reverse):
    first, last = (masks[-1], masks[0]) if reverse else (masks[0], masks[-1])
    h, w = first.shape
    y, x = np.mgrid[0:h:8, 0:w:8]
    xy = np.stack((x, y), axis=2) + 3.5
    layer = first[y+3, x+3]
    if reverse:
        rotation = cv2.invertAffineTransform(rotation)
        velocity = -velocity
    target = np.where(layer[..., None], xy+velocity, xy @ rotation[:, :2].T+rotation[:, 2])
    u, v = np.rint(target).astype(int).transpose(2, 0, 1)
    inside = (u >= 8) & (u < w-8) & (v >= 8) & (v < h-8)
    visible = inside & (layer == last[v.clip(0, h-1), u.clip(0, w-1)])
    # Restrict to cells fully inside one source layer and to visible destinations.
    span = cv2.morphologyEx(first, cv2.MORPH_GRADIENT, np.ones((9, 9), np.uint8))
    visible &= (span[y+3, x+3] == 0) & (y+8 <= h) & (x+8 <= w)
    edge = cv2.dilate(span, np.ones((25, 25), np.uint8))[y+3, x+3] != 0
    return target-xy, {"edge": visible & edge, "interior": visible & ~edge}


def measure(gpus, count):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(("seed", "method", "area", "epe_sum", "points", "above_two", "sse"))
    for seed in range(27000, 27000+count):
        frames, masks, rotation, velocity = scene(seed)
        labels = [truth(masks, rotation, velocity, rev) for rev in (False, True)]
        for name, gpu in gpus.items():
            pred = gpu.interpolate_batch(frames[0], frames[4], 4)
            field = flow_grid(gpu, frames[0].shape, 1)
            sse = sum(round(cv2.norm(im, ref, cv2.NORM_L2SQR)) for im, ref in zip(pred, frames[1:4]))
            errors = [np.linalg.norm(field[..., 2*i:2*i+2]-target, axis=2)
                      for i, (target, _) in enumerate(labels)]
            for area in ("edge", "interior"):
                err = np.concatenate([e[regions[area]] for e, (_, regions) in zip(errors, labels)])
                writer.writerow((seed, name, area, err.sum(), len(err), np.count_nonzero(err > 2), sse))
    return out.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--count", type=int, default=16)
    parser.add_argument("--names", nargs="+", default=["base", "near", "compact", "fraction", "stable", "cross"])
    args = parser.parse_args()
    cv2.setNumThreads(2)
    with variants(args.folder, args.adapter, [n+"-probe" for n in args.names]) as devices:
        data = measure(dict(zip(args.names, devices.values())), args.count)
    atomic_write(args.folder / f"motion-{args.adapter}.csv", data.encode())
