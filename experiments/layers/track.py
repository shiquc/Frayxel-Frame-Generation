"""Measure horizontal movement of fixed landmarks in the GoW 68 test window."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from experiments.flow17.evaluate import read_windows
from experiments.side11.bench import variants


# Coordinates on an 800x450 preview of the first input.
POINTS = {"head": (209, 134), "shoulder": (222, 192), "axe": (136, 188),
          "hand": (305, 330), "wall": (137, 70), "pillar": (601, 77),
          "floor": (514, 325), "rune": (435, 101)}


def locate(gray, patch, x, y, rx, ry):
    """Normalized correlation with parabolic peak interpolation in X."""
    h, w = patch.shape
    x0 = max(0, x - rx)
    y0 = max(0, y - ry)
    scores = cv2.matchTemplate(gray[y0:y+ry+h, x0:x+rx+w], patch, cv2.TM_CCOEFF_NORMED)
    _, peak, _, (i, j) = cv2.minMaxLoc(scores)
    frac = 0
    if 0 < i < scores.shape[1]-1:
        a, b, c = map(float, scores[j, i-1:i+2])
        if 2*b > a+c:
            frac = (c-a) / (2*(2*b-a-c))
    return x0+i+frac, y0+j, peak


def inspect_grid(frames, gpu, name, writer):
    """Sample forward vectors around first-frame landmarks in full-size pixels."""
    width = frames[0].shape[1]
    scale = width / 800
    for level in range(5, -1, -1):
        grid = flow_grid(gpu, frames[0].shape, level)
        y, x = (np.indices(grid.shape[:2]) + 0.5) * (4 << level)
        for point in ("head", "pillar"):
            u, v = POINTS[point]
            radius = max(12*scale, 2 << level)
            mask = np.maximum(abs(x-u*scale), abs(y-v*scale)) <= radius
            vx = grid[..., 0][mask]
            writer.writerow((width, point, name, level, len(vx), vx.min(), np.median(vx),
                            vx.max(), (vx > 40*scale).sum(), (vx < -40*scale).sum()))


def track(frames, preds, writer):
    scale = frames[0].shape[1] / 800
    gray = [cv2.cvtColor(im, cv2.COLOR_RGB2GRAY) for im in frames]
    generated = {k: [cv2.cvtColor(im, cv2.COLOR_RGB2GRAY) for im in pair] for k, pair in preds.items()}
    for label, (u, v) in POINTS.items():
        actor = label in ("head", "shoulder", "axe", "hand")
        r = round((22 if actor else 13)*scale)
        # Avoid matching the actor to similarly lit distant scenery.
        rx = round((46 if actor else 125)*scale)
        x, y = round(u*scale)-r, round(v*scale)-r
        patch = gray[0][y:y+2*r+1, x:x+2*r+1]
        ref = [(x, y, 1.)] + [locate(im, patch, x, y, rx, round(42*scale))
                              for im in gray[1:]]
        for name, images in generated.items():
            pos = [ref[0]]
            for im, (px, py, _) in zip(images, ref[1:3]):
                pos.append(locate(im, patch, round(px), py, round(14*scale), round(14*scale)))
            pos.append(ref[-1])
            for i in range(1, 4):
                mae = ""
                if i < 3:
                    left, top = round(ref[i][0]), ref[i][1]
                    roi = np.s_[top:top+2*r+1, left:left+2*r+1]
                    mae = cv2.absdiff(preds[name][i-1][roi], frames[i][roi]).mean()
                writer.writerow((frames[0].shape[1], label, name, i,
                                 ref[i][0]-ref[i-1][0], pos[i][0]-pos[i-1][0],
                                 ref[i][2], pos[i][2], mae))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--adapter", type=int, default=1)
    args = p.parse_args()
    cv2.setNumThreads(2)
    source = [("gow", "frayxel-v04-motion-20261213/17.mp4", [68])]
    with (variants(args.folder, args.adapter, ("base", "grid", "split", "parent"), False) as gpus,
          variants(args.folder, args.adapter, ("base",), False) as control,
          (args.folder / f"track-{args.adapter}.csv").open("w", newline="") as f,
          (args.folder / f"motion-{args.adapter}.csv").open("w", newline="") as g):
        local = control["base"]
        if local.lib.fxSetWideMotion(local.handle, 0):
            raise RuntimeError(local.lib.fxLastError())
        gpus["local"] = local
        out = csv.writer(f)
        motion = csv.writer(g)
        motion.writerow("width point method level cells min_x median_x max_x far_right far_left".split())
        out.writerow("width point method step ref_dx dx ref_corr corr mae".split())
        for _, frames in read_windows(args.clips, source):
            if len(frames) == 4:
                preds = {k: gpu.interpolate_batch(frames[0], frames[-1], 3) for k, gpu in gpus.items()}
                for name in ("base", "local", "parent"):
                    inspect_grid(frames, gpus[name], name, motion)
                print(frames[0].shape[1], {k: np.count_nonzero(pred != preds["base"]) for k, pred in preds.items()})
                track(frames, preds, out)
