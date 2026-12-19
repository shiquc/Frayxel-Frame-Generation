"""Sampled offline test of a time-symmetric one-sided correction on 4x frames."""

import argparse
import csv
import io
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from frayxel.gpu import D3D11
from frayxel.model import atomic_write
from .evaluate import cases
from .gate import fit, load, save, select
from .train import scene


SIZE = 15


def read(image, xy):
    # OpenCV limits each remap dimension to less than 32767.
    if len(xy) > 32000:
        return np.concatenate([read(image, xy[i:i+32000]) for i in range(0, len(xy), 32000)])
    return cv2.remap(image, xy[:, None].astype(np.float32), None, cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE)[:, 0].astype(np.float32)


def side(first, last, forward, backward, step, xy, t):
    """Pull one visible surface. Check projected position, color and reverse motion."""
    start = xy + t*read(backward, (xy+.5)/step-.5)
    velocity = read(forward, (start+.5)/step-.5)
    source = xy-t*velocity
    end = source+velocity
    limit = np.array(first.shape[1::-1])-1
    inside = np.all((source >= 0) & (source <= limit), axis=1)
    end_valid = np.all((end >= 0) & (end <= limit), axis=1)
    color = read(first, source)
    delta = np.max(abs(color-read(last, end)), axis=1)
    cycle = np.linalg.norm(velocity+read(backward, (end+.5)/step-.5), axis=1)
    miss = np.linalg.norm(start-source, axis=1)
    info = np.column_stack((delta/64, cycle/step, miss/step, np.linalg.norm(velocity, axis=1)/32,
                            ~end_valid, ~inside))
    return color, info, inside


def options(a, b, base, grid, step, xy):
    """Predict from endpoints, existing generated pixels and the grid. No references."""
    f, r = grid[..., :2], grid[..., 2:]
    for i, t in enumerate((.25, .5, .75)):
        left, linfo, lok = side(a, b, f, r, step, xy, t)
        right, rinfo, rok = side(b, a, r, f, step, xy, 1-t)
        original = base[i, xy[:, 1], xy[:, 0]].astype(np.float32)
        separation = np.max(abs(left-right), axis=1)

        def choice(color, own, other, valid, distance):
            change = np.max(abs(original-color), axis=1)
            x = np.column_stack((own, other, separation/64, change/64,
                                 np.full(len(xy), distance))).astype(np.float32)
            active = valid & (separation >= 20) & (change >= 8)
            return x.clip(0, 5), np.rint(.5*(original+color)), active

        yield original, choice(left, linfo, rinfo, lok, t), choice(right, rinfo, linfo, rok, 1-t)


def sample(gpu, frames, rng, count):
    a, b = frames[0], frames[-1]
    base = gpu.interpolate_batch(a, b, 4)
    h, w = a.shape[:2]
    idx = rng.choice(h*w, min(count, h*w), replace=False)
    xy = np.column_stack((idx % w, idx//w)).astype(np.int32)
    level = int(gpu.half_flow)
    grid = flow_grid(gpu, a.shape, level)
    for i, (original, left, right) in enumerate(options(a, b, base, grid, 4 << level, xy)):
        ref = frames[i+1][xy[:, 1], xy[:, 0]].astype(np.int32)
        sse = np.sum((original.astype(np.int32)-ref)**2, axis=1)
        yield ref, sse, left, right


def train(gpus, path, count, *, columns=None, width=12):
    rng = np.random.default_rng(714)
    x, y = [], []
    for seed in range(20000, 20000+count):
        gpu = gpus[(seed//2) % 2]
        for ref, sse, left, right in sample(gpu, scene(seed), rng, 1536):
            for features, rgb, active in (left, right):
                diff = sse-np.sum((rgb.astype(np.int32)-ref)**2, axis=1)
                subset = features[active]
                x.append(subset if columns is None else subset[:, columns])
                y.append(diff[active])
    print("Training side decisions", sum(map(len, y)), flush=True)
    save(path, fit(np.concatenate(x), np.concatenate(y), width=width))


def decide(model, left, right):
    # Use a single shared model. Reject conflicts instead of choosing by side order.
    a = left[2] & select(model, left[0])
    b = right[2] & select(model, right[0])
    return a & ~b, b & ~a


def evaluate(gpu, model, samples):
    rng = np.random.default_rng(1729)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(("set", "case", "pixels", "sse", "saved", "oracle", "changed", "worse"))
    for group, name, frames in samples:
        total = np.zeros(6, np.int64)
        for ref, sse, left, right in sample(gpu, frames, rng, 8192):
            take_a, take_b = decide(model, left, right)
            gains = []
            for _, rgb, active in (left, right):
                diff = sse-np.sum((rgb.astype(np.int32)-ref)**2, axis=1)
                gains.append(np.where(active, diff, 0))
            saved = gains[0]*take_a + gains[1]*take_b
            total += [len(sse), sse.sum(), saved.sum(), np.maximum(0, np.maximum(*gains)).sum(),
                      np.count_nonzero(take_a | take_b), np.count_nonzero(saved < 0)]
        writer.writerow((group, name, *total))
    return output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--count", type=int, default=160, help="Training clips, 0 reuses the model")
    args = parser.parse_args()
    if not 0 <= args.count <= 2000:
        parser.error("Training and evaluation seeds must stay separate")
    cv2.setNumThreads(1)
    path = args.directory / "side.npz"
    with D3D11(args.adapter) as full, D3D11(args.adapter, performance=True, half_flow=True) as half:
        if args.count:
            train((full, half), path, args.count)
        model = load(path, SIZE)
        for profile, gpu in (("standard", full), ("performance", half)):
            data = evaluate(gpu, model, cases(48, args.shots, 3))
            atomic_write(args.directory / f"side-{profile}.csv", data.encode())
            for group in ("synthetic", "shots"):
                rows = [r for r in csv.DictReader(io.StringIO(data)) if r["set"] == group]
                if rows:
                    totals = [sum(int(r[k]) for r in rows) for k in list(rows[0])[2:]]
                    print(profile, group, totals, "wins", sum(int(r["saved"]) > 0 for r in rows), flush=True)
