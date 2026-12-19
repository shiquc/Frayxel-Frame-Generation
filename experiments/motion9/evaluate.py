"""Score three sparse corrections against unmodified 4x GPU output."""

import argparse
import csv
import io
import math
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from experiments.coverage.compare import shifted_scene, window
from experiments.coverage.diagnose import flow_grid
from frayxel.batch_benchmark import windows
from frayxel.batch_sequence import frame_errors
from frayxel.gpu import D3D11
from frayxel.model import atomic_write
from .model import grid_points, load, predict, propose
from .train import clip, targets


def projections(a, b, pairs, residual):
    """Yield unique destinations, proposed RGB and the pair owning each pixel."""
    if not len(pairs):
        return
    h, w = a.shape[:2]
    left, right = pairs[:, :2], pairs[:, 2:]
    motion = (right-left).astype(np.float32) + residual
    offsets = np.mgrid[-2:3, -2:3].reshape(2, -1).T
    for index, t in enumerate((.25, .5, .75)):
        # The integer endpoints center the footprint. Corrections move sampling positions.
        center = np.rint(left*(1-t)+right*t).astype(np.int32)
        xy = center[:, None]+offsets
        shift = motion[:, None]
        start = xy.astype(np.float32)-t*shift
        end = xy.astype(np.float32)+(1-t)*shift
        first = cv2.remap(a, start, None, cv2.INTER_LINEAR).astype(np.int16)
        last = cv2.remap(b, end, None, cv2.INTER_LINEAR)
        limit = np.array([w-1, h-1])
        valid = (np.all((start >= 0) & (start <= limit) & (end >= 0) & (end <= limit), axis=2)
                 & (np.max(abs(first-last), axis=2) <= 24))
        x, y = xy[valid].T
        locations, ids, counts = np.unique(y*w+x, return_index=True, return_counts=True)
        single = counts == 1
        colors = np.rint(first*(1-t)+last*t).astype(np.uint8)
        chosen = ids[single]
        yield index, locations[single], colors[valid][chosen], np.nonzero(valid)[0][chosen]


def project(a, b, base, pairs, residual):
    """One trajectory per accepted pair, sampled at three original time positions."""
    if not len(pairs):
        return base
    output = base.copy()
    for index, locations, colors, _ in projections(a, b, pairs, residual):
        output[index].reshape(-1, 3)[locations] = colors
    return output


def methods(features, confidence, residual):
    rule = (features[:, 1] < .5) & (features[:, 2] < .2)
    accepted = confidence >= .95
    zeros = np.zeros_like(residual)
    return (("base", np.zeros(len(features), bool), zeros), ("rule", rule, zeros),
            ("confidence", accepted, zeros), ("corrected", accepted, residual))


def cases(shots, count):
    for seed in range(15000, 15000+count):
        frames, labels, velocity = clip(seed, diagonal=True)
        yield "new", seed, frames, labels, velocity
    for seed in range(4800, 4808):
        for camera in (0, -4):
            for speed in (5, 15):
                frames, labels = shifted_scene(seed, camera, speed, 2)
                yield "dev8", f"{seed}/{camera}/{speed}", frames, labels, None
    if shots:
        for name, frames in windows(shots, 3):
            yield "shots", name, frames, None, None


def evaluate(gpu, model, shots, count, grid=False):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(("set", "case", "method", "points", "kept", "true", "positive", "distance",
                     "sse", "thin_sse", "edge_l1", "edge_pixels", "match_ms", "network_ms", "project_ms"))
    for group, name, frames, labels, velocity in cases(shots, count):
        a, b = frames[0], frames[4]
        base = gpu.interpolate_batch(a, b, 4)
        batch = window(frames)
        if grid:
            level = int(gpu.half_flow)
            field = flow_grid(gpu, a.shape, level)
        t0 = perf_counter()
        pairs, features = grid_points(a, b, field, 4 << level) if grid else propose(a, b)
        t1 = perf_counter()
        confidence, residual = predict(model, features)
        t2 = perf_counter()
        # Supervision only contributes to the metrics below.
        truth = targets(pairs, labels, velocity) if velocity is not None else None
        for method, keep, adjustment in methods(features, confidence, residual):
            start = perf_counter()
            pred = project(a, b, base, pairs[keep], adjustment[keep])
            elapsed = perf_counter()-start
            rows = list(frame_errors(batch, pred))
            thin = correct = positive = error = 0
            if labels is not None:
                for i in (1, 2, 3):
                    mask = (labels[i] == 2) if group == "dev8" else (labels[i] % 2 == 1)
                    thin += round(cv2.norm(cv2.absdiff(pred[i-1], frames[i])[mask], cv2.NORM_L2SQR))
            if truth is not None:
                valid = truth[:, 0].astype(bool)
                included = valid & keep
                correct, positive = int(included.sum()), int(valid.sum())
                error = np.linalg.norm(adjustment[included]-truth[included, 1:], axis=1).sum()
            writer.writerow((group, name, method, len(pairs), int(keep.sum()), correct, positive,
                             error, sum(r[8] for r in rows), thin, sum(r[5] for r in rows),
                             sum(r[4] for r in rows), (t1-t0)*1e3, (t2-t1)*1e3, elapsed*1e3))
    return output.getvalue()


def report(data):
    rows = list(csv.DictReader(io.StringIO(data)))
    for group in dict.fromkeys(r["set"] for r in rows):
        baseline = [r for r in rows if r["set"] == group and r["method"] == "base"]
        for method in ("base", "rule", "confidence", "corrected"):
            sample = [r for r in rows if r["set"] == group and r["method"] == method]

            def total(key, records=sample):
                return sum(float(r[key]) for r in records)

            def gain(key):
                old, new = total(key, baseline), total(key)
                if old == new:
                    return 0.
                return 10*math.log10(old/new) if min(old, new) else (math.inf if old else -math.inf)

            diff = np.array([int(x["sse"])-int(y["sse"]) for x, y in zip(sample, baseline)])
            edge = total("edge_l1")/max(1, 3*total("edge_pixels"))
            print(group, method, f'{gain("sse"):+.5f} dB, thin {gain("thin_sse"):+.5f}, edge {edge:.5f}',
                  f'{sum(diff<0)}/{sum(diff>0)}/{sum(diff==0)}, accepted {int(total("kept"))}')
            if group == "new" and method != "base":
                print(f'precision {total("true")/max(1,total("kept")):.4f}, '
                      f'recall {total("true")/max(1,total("positive")):.4f}, '
                      f'EPE {total("distance")/max(1,total("true")):.4f}')
            if method == "corrected":
                times = [[float(r[k]) for k in ("match_ms", "network_ms", "project_ms")] for r in sample]
                print("CPU stage medians (ms)", np.median(times, axis=0).round(4))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--count", type=int, default=48)
    parser.add_argument("--performance", action="store_true")
    parser.add_argument("--grid", action="store_true")
    args = parser.parse_args()
    if args.count < 1 or args.csv.suffix.lower() != ".csv":
        parser.error("Use a positive count and a .csv output path")
    cv2.setNumThreads(1)
    with D3D11(args.adapter, performance=args.performance, half_flow=args.performance) as gpu:
        if not gpu.embedded_shaders:
            raise RuntimeError("Use the unchanged SDK shader bundle")
        print(gpu.adapter, flush=True)
        model = load(args.model, "grid" if args.grid else "points")
        data = evaluate(gpu, model, args.shots, args.count, args.grid)
    atomic_write(args.csv, data.encode())
    report(data)
