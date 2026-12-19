"""Offline 4x motion coverage and sparse forward projection, using the SDK's own grids."""

import argparse
import csv
import ctypes as ct
import io
import math
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

from frayxel.batch_benchmark import windows
from frayxel.gpu import D3D11
from frayxel.model import atomic_write


def flow_grid(gpu, shape, level):
    """Read FP16 block vectors in full image pixel units after interpolate_batch."""
    if not gpu.embedded_shaders or not hasattr(gpu.lib, "fxReadFlowGrid"):
        raise RuntimeError("Set FRAYXEL_DLL to the matching frayxel_flow_probe.dll")
    step = 4 << level
    h, w = [(v + step - 1) // step for v in shape[:2]]
    grid = np.empty((h, w, 4), np.float16)
    read = gpu.lib.fxReadFlowGrid
    read.argtypes = [ct.c_void_p, ct.c_uint, ct.c_uint, ct.c_uint, ct.c_void_p, ct.c_size_t]
    read.restype = ct.c_int
    if read(gpu.handle, level, w, h, grid.ctypes.data, grid.nbytes):
        raise RuntimeError(gpu.lib.fxLastError().decode(errors="replace"))
    return grid.astype(np.float32) * (1 << level)


def scene(seed, camera, speed):
    """Integer translations give exact visibility and motion labels, including thin strips."""
    rng = np.random.default_rng(seed)
    bg, fg = [cv2.resize(rng.integers(20, 236, (90, 160, 3), dtype=np.uint8),
                         (640, 360), interpolation=cv2.INTER_LINEAR) for _ in range(2)]
    frames, labels = [], []
    for i in range(5):
        x = i * speed
        ids = np.zeros(bg.shape[:2], np.uint8)
        ids[70:290, 180+x:300+x] = 1
        ids[70:290, 420+x:428+x] = 2
        frames.append(np.where(ids[..., None] > 0, np.roll(fg, x, axis=1),
                               np.roll(bg, camera*i, axis=1)))
        labels.append(ids)
    return frames, labels


def regions(labels, camera, phase):
    # Only background needs the visibility test. Both strips are visible at both ends.
    visible_a = np.roll(labels[0], camera*phase, axis=1) == 0
    visible_b = np.roll(labels[4], camera*(phase-4), axis=1) == 0
    ids = labels[phase]
    inside = np.zeros_like(ids, bool)
    inside[32:-32, 32:-32] = True
    bg = (ids == 0) & inside
    return {"wide": (ids == 1) & inside, "thin": (ids == 2) & inside,
            "A_only": bg & visible_a & ~visible_b, "B_only": bg & visible_b & ~visible_a,
            "both": bg & visible_a & visible_b, "neither": bg & ~visible_a & ~visible_b}


def coverage(grid, labels, speed, level, vertical=0):
    """Fraction of source foreground pixels whose own cell moves to within 2 px of truth."""
    for tag, layer in (("wide", 1), ("thin", 2)):
        hits = pixels = 0
        for ids, channel, sign in ((labels[0], 0, 1), (labels[4], 2, -1)):
            y, x = np.nonzero(ids == layer)
            step = 4 << level
            flow = grid[y // step, x // step, channel:channel+2]
            delta = flow - [sign*4*speed, sign*4*vertical]
            hits += np.count_nonzero(np.sum(delta**2, axis=1) <= 4)
            pixels += len(x)
        yield tag, hits, pixels


def grid_matches(a, b, grid, step):
    """Select large, reversible grid motions with similar endpoint colors."""
    h, w = a.shape[:2]
    gy, gx = np.indices(grid.shape[:2])
    x, y = gx*step, gy*step
    dx, dy = np.rint(grid[..., :2]).astype(np.int32).transpose(2, 0, 1)
    u, v = x+dx, y+dy
    valid = ((x+step <= w) & (y+step <= h) & (u >= 0) & (v >= 0) &
             (u+step <= w) & (v+step <= h) & (np.maximum(abs(dx), abs(dy)) >= step))
    x, y, u, v = [c[valid] for c in (x, y, u, v)]
    back = grid[(v+step//2)//step, (u+step//2)//step, 2:]
    consistent = (abs(back[:, 0]+u-x) <= 1) & (abs(back[:, 1]+v-y) <= 1)
    x, y, u, v = [c[consistent] for c in (x, y, u, v)]
    # Check the four corners once for all phases. Ignore ambiguous low-contrast matches.
    p = np.array([0, 0, step-1, step-1])
    q = np.array([0, step-1, 0, step-1])
    left = a[y[:, None]+p, x[:, None]+q].astype(np.int16)
    right = b[v[:, None]+p, u[:, None]+q]
    match = np.max(abs(left-right), axis=(1, 2))
    change = np.mean(abs(left-b[y[:, None]+p, x[:, None]+q]), axis=(1, 2))
    keep = np.flatnonzero((match <= 6) & (change >= 16))
    # At most 5% of cells, ranked by change. Reject pixels with competing destinations.
    budget = (gx.size+19)//20
    if len(keep) > budget:
        keep = keep[np.argsort(-change[keep], kind="stable")[:budget]]
    return x[keep], y[keep], u[keep], v[keep]


def anchors(a, b):
    """Independent trial: match distinctive changed corners without using the flow field."""
    h, w = a.shape[:2]
    changed = cv2.cvtColor(cv2.absdiff(a, b), cv2.COLOR_RGB2GRAY) >= 16
    # At most one 5x5 patch per 512 pixels on average. No quadratic pair search.
    def keys(image):
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        response = cv2.cornerMinEigenVal(gray, 3)
        peaks = (response > 0.0005) & (response == cv2.dilate(response, np.ones((5, 5), np.uint8)))
        y, x = np.nonzero((changed & peaks)[2:-2, 2:-2])
        keep = np.argsort(-response[y+2, x+2], kind="stable")[:h*w//512]
        x, y = x[keep], y[keep]
        # One 32-bit key per patch. Discard duplicates on either side, including repeated UI.
        key = np.zeros(len(x), np.uint32)
        for dy, dx in ((1, 1), (1, 3), (3, 1), (3, 3)):
            key = (key << 8) | gray[y+dy, x+dx]
        values, first, count = np.unique(key, return_index=True, return_counts=True)
        unique = count == 1
        return values[unique], x[first[unique]], y[first[unique]]

    ka, ax, ay = keys(a)
    kb, bx, by = keys(b)
    _, i, j = np.intersect1d(ka, kb, assume_unique=True, return_indices=True)
    x, y, u, v = ax[i], ay[i], bx[j], by[j]
    # A matching key alone is insufficient. Verify the entire inner 3x3 patch.
    p, q = np.indices((3, 3)).reshape(2, -1)+1
    delta = a[y[:, None]+p, x[:, None]+q].astype(np.int16)-b[v[:, None]+p, u[:, None]+q]
    ok = (np.max(abs(delta), axis=(1, 2)) <= 6) & (np.maximum(abs(x-u), abs(y-v)) >= 4)
    return x[ok], y[ok], u[ok], v[ok]


def project(a, b, matches, step, baseline):
    """Only endpoints and proposed motion are available, never labels or reference images."""
    w = a.shape[1]
    x, y, u, v = [c[:, None] for c in matches]
    p, q = np.indices((step, step)).reshape(2, -1)
    first = a[y+p, x+q].astype(np.int16)
    last = b[v+p, u+q].astype(np.int16)
    ok = np.max(abs(first-last), axis=-1) <= 6
    result = baseline.copy()
    for i in (1, 2, 3):
        tx = np.rint(((4-i)*x+i*u)/4).astype(int)+q
        ty = np.rint(((4-i)*y+i*v)/4).astype(int)+p
        loc, idx, counts = np.unique((ty*w+tx)[ok], return_index=True, return_counts=True)
        unique = counts == 1
        rgb = ((4-i)*first+i*last+2)//4
        result[i-1].reshape(-1, 3)[loc[unique]] = rgb[ok][idx[unique]]
    return result


def reveal(a, b, grid, matches, step, baseline):
    """Predict background exposed behind a tracked tile using the opposite frame."""
    h, w = a.shape[:2]
    motion = np.rint(grid[..., :2]).astype(np.int32)
    bg = np.rint(np.median(motion.reshape(-1, 2), axis=0)).astype(np.int32)
    if np.mean(np.all(motion == bg, axis=2)) < .5:
        return baseline
    x, y, u, v = matches
    keep = np.maximum(abs(u-x-bg[0]), abs(v-y-bg[1])) >= step
    p, q = np.indices((step, step)).reshape(2, -1)
    left = np.stack((x[keep, None]+q, y[keep, None]+p), axis=-1).reshape(-1, 2)
    right = np.stack((u[keep, None]+q, v[keep, None]+p), axis=-1).reshape(-1, 2)
    result = baseline.copy()

    def inside(xy):
        return (xy[:, 0] >= 0) & (xy[:, 0] < w) & (xy[:, 1] >= 0) & (xy[:, 1] < h)

    for i in (1, 2, 3):
        locations, colors = [], []
        for src, dst, start, end, delta, t in ((a, b, left, right, bg, i),
                                              (b, a, right, left, -bg, 4-i)):
            # Follow the background under the object. Where the object would have
            # to come from at this phase, require an unchanged background match.
            relative = end-start-delta
            upstream = start-np.rint(t*relative/4).astype(int)
            target = start+np.rint(t*delta/4).astype(int)
            valid = inside(start+delta) & inside(upstream) & inside(upstream+delta) & inside(target)
            s, e, z = start[valid], end[valid], upstream[valid]
            old = src[s[:, 1], s[:, 0]].astype(np.int16)
            other = dst[(s+delta)[:, 1], (s+delta)[:, 0]]
            stable = src[z[:, 1], z[:, 0]].astype(np.int16)-dst[(z+delta)[:, 1], (z+delta)[:, 0]]
            ok = ((np.max(abs(stable), axis=1) <= 5) &
                  (np.max(abs(old-dst[e[:, 1], e[:, 0]]), axis=1) <= 6) &
                  (np.max(abs(old-other), axis=1) >= 24))
            xy = target[valid][ok]
            locations.append(xy[:, 1]*w+xy[:, 0])
            colors.append(other[ok])
        loc, idx, counts = np.unique(np.concatenate(locations), return_index=True, return_counts=True)
        unique = counts == 1
        result[i-1].reshape(-1, 3)[loc[unique]] = np.concatenate(colors)[idx[unique]]
    return result


def block_gains(delta):
    """Signed SSE savings for each output block, including partial right/bottom blocks."""
    rows = np.add.reduceat(delta, np.arange(0, delta.shape[0], 8), axis=0, dtype=np.int64)
    return np.add.reduceat(rows, np.arange(0, delta.shape[1], 8), axis=1)


def score(ref, base, trial, masks, synthetic):
    old = np.sum((base.astype(np.int32)-ref)**2, axis=2)
    new = np.sum((trial.astype(np.int32)-ref)**2, axis=2)
    rows = []
    for region, mask in masks.items():
        before, after = old[mask], new[mask]
        rows.append((region, before.size, before.sum(dtype=np.int64), after.sum(dtype=np.int64),
                     np.count_nonzero(after < before), np.count_nonzero(after > before)))
    crop = np.s_[32:-32, 32:-32] if synthetic else np.s_[:, :]
    return rows, block_gains(old[crop]-new[crop])


def summarize(data):
    totals = defaultdict(lambda: np.zeros(7, dtype=np.int64))
    for row in csv.DictReader(io.StringIO(data)):
        base, trial, shared, separate = (int(row[key]) for key in
                                        ("base_sse", "trial_sse", "shared_saved", "separate_saved"))
        totals[row["set"], row["method"]] += [base, trial, shared, separate, trial < base,
                                              trial > base, trial == base]
    print("set method actual_dB oracle_shared_dB oracle_separate_dB better/worse/tied")
    for (group, method), (base, trial, shared, separate, wins, losses, ties) in totals.items():
        def gain(value):
            if value == base:
                return 0.
            return 10*math.log10(base/value) if base and value else (math.inf if base else -math.inf)
        print(group, method, *(f"{gain(v):+.5f}" for v in (trial, base-shared, base-separate)),
              f"{wins}/{losses}/{ties}")


def run(gpu, output, count, shots, limit):
    metrics, flows, potential = io.StringIO(), io.StringIO(), io.StringIO()
    writer, vectors = csv.writer(metrics), csv.writer(flows)
    oracle = csv.writer(potential)
    oracle.writerow(("set", "case", "method", "base_sse", "trial_sse", "shared_saved", "separate_saved"))
    writer.writerow(("case", "method", "phase", "tiles", "region", "pixels", "base_sse", "trial_sse",
                     "improved", "worse"))
    vectors.writerow(("case", "level", "region", "hits", "pixels"))
    level = int(gpu.half_flow)

    def measure(name, frames, labels=None, camera=0, speed=0):
        a, b = frames[0], frames[-1]
        base = gpu.interpolate_batch(a, b, 4)
        grid = flow_grid(gpu, a.shape, level)
        step = 4 << level
        selected = grid_matches(a, b, grid, step)
        for method, size, matches in (("grid", step, selected), ("anchors", 5, anchors(a, b)),
                                      ("reveal", step, selected)):
            trial = (reveal(a, b, grid, matches, size, base) if method == "reveal"
                     else project(a, b, matches, size, base))
            gains, total = [], 0
            for i in (1, 2, 3):
                masks = regions(labels, camera, i) if labels is not None else {"shot": slice(None)}
                rows, delta = score(frames[i], base[i-1], trial[i-1], masks, labels is not None)
                gains.append(delta)
                for row in rows:
                    total += row[2]
                    writer.writerow((name, method, i, len(matches[0]), *row))
            # Ground truth is used only here, after all outputs have been generated.
            combined = np.sum(gains, axis=0)
            oracle.writerow(("synthetic" if labels is not None else "shots", name, method,
                             total, total-combined.sum(), np.maximum(combined, 0).sum(),
                             np.maximum(gains, 0).sum()))
        if labels is not None:
            # The fixed 640x360 scene ends at 40x23 (level 4).
            for j in range(level, 5):
                field = grid if j == level else flow_grid(gpu, a.shape, j)
                for row in coverage(field, labels, speed, j):
                    vectors.writerow((name, j, *row))

    for seed in range(3721, 3721+count):
        for camera in (0, -4):
            for speed in (5, 15):
                frames, labels = scene(seed, camera, speed)
                measure(f"{seed}/{camera}/{speed}", frames, labels, camera, speed)
    if shots:
        for name, frames in windows(shots, limit):
            measure(name, frames)
    atomic_write(output / "motion.csv", flows.getvalue().encode())
    atomic_write(output / "errors.csv", metrics.getvalue().encode())
    atomic_write(output / "potential.csv", potential.getvalue().encode())
    summarize(potential.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--limit", type=int, default=2)
    parser.add_argument("--seeds", type=int, default=8)
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--performance", action="store_true")
    args = parser.parse_args()
    if args.seeds < 1 or args.limit < 1:
        parser.error("Use positive counts")
    with D3D11(args.adapter, performance=args.performance, half_flow=args.performance) as gpu:
        print(gpu.adapter)
        run(gpu, args.output, args.seeds, args.shots, args.limit)
