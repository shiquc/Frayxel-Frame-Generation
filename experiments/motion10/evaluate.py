"""Compare shared 4x correction gates to the SDK and the ungated dev9 model."""

import argparse
import csv
import io
import math
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from experiments.coverage.compare import window
from experiments.coverage.diagnose import flow_grid
from experiments.motion9.evaluate import project
from experiments.motion9.model import load as load_motion
from frayxel.batch_benchmark import windows
from frayxel.batch_sequence import frame_errors
from frayxel.gpu import D3D11
from frayxel.model import atomic_write
from .gate import EARLY, FULL, candidates, compose, load, preview, savings, select
from .train import scene


def cases(count, shots, limit):
    for seed in range(23000, 23000+count):
        yield "synthetic", str(seed), scene(seed)
    if shots:
        for name, frames in windows(shots, limit):
            yield "shots", name, frames


def evaluate(gpu, directory, samples):
    motion = load_motion(directory / "grid.npz", "grid")
    early = load(directory / "early.npz", EARLY)
    full = load(directory / "full.npz", FULL)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(("set", "case", "method", "accepted", "sse", "edge_l1", "edge_pixels",
                     "changed", "worse", "match_ms", "post_ms", "oracle_saved"))
    level = int(gpu.half_flow)
    for group, name, frames in samples:
        a, b = frames[0], frames[-1]
        base = gpu.interpolate_batch(a, b, 4)
        field = flow_grid(gpu, a.shape, level)
        t0 = perf_counter()
        pairs, residual, context = candidates(a, b, field, 4 << level, motion)
        common = (perf_counter()-t0)*1000
        # Keep the reference images out of every inference path.
        t0 = perf_counter()
        mask = select(early, context)
        fast = project(a, b, base, pairs[mask], residual[mask])
        early_ms = (perf_counter()-t0)*1000
        t0 = perf_counter()
        previous = project(a, b, base, pairs, residual)
        old_ms = (perf_counter()-t0)*1000
        t0 = perf_counter()
        edits, x = preview(a, b, base, pairs, residual, context)
        take = select(full, x)
        guarded = compose(base, edits, take)
        full_ms = (perf_counter()-t0)*1000
        gains = savings(base, frames[1:4], edits, len(x))
        oracle = int(gains[gains > 0].sum())
        batch = window(frames)
        for method, pred, kept, elapsed in (("base", base, 0, 0), ("dev9", previous, len(x), old_ms),
                                            ("early", fast, mask.sum(), early_ms),
                                            ("full", guarded, take.sum(), full_ms)):
            rows = list(frame_errors(batch, pred))
            changed = worse = 0
            if pred is not base:
                for src, result, ref in zip(base, pred, frames[1:4]):
                    different = cv2.bitwise_not(cv2.inRange(cv2.absdiff(src, result), (0,)*3, (0,)*3))
                    y, xx = np.nonzero(different)
                    target = ref[y, xx].astype(np.int32)
                    changed += len(y)
                    worse += np.count_nonzero(np.sum((result[y, xx]-target)**2, axis=1) >
                                              np.sum((src[y, xx]-target)**2, axis=1))
            writer.writerow((group, name, method, kept, sum(r[8] for r in rows), sum(r[5] for r in rows),
                             sum(r[4] for r in rows), changed, worse, common if method != "base" else 0,
                             elapsed, oracle))
    return buffer.getvalue()


def gain_db(old, new):
    if old == new:
        return 0.0
    if not old or not new:
        return math.inf if old else -math.inf
    return 10*math.log10(old/new)


def report(data):
    rows = list(csv.DictReader(io.StringIO(data)))
    for group in dict.fromkeys(r["set"] for r in rows):
        for method in ("base", "dev9", "early", "full"):
            part = [r for r in rows if r["set"] == group and r["method"] == method]
            sse = np.array([int(r["sse"]) for r in part], np.int64)
            if method == "base":
                ref = sse
                oracle = sum(int(r["oracle_saved"]) for r in part)
                print(group, "oracle SSE saved", oracle, "base", ref.sum())
            changed, worse, edge, pixels, kept = [sum(int(r[k]) for r in part) for k in
                                                  ("changed", "worse", "edge_l1", "edge_pixels", "accepted")]
            elapsed = np.median([float(r["post_ms"])+float(r["match_ms"]) for r in part])
            db = gain_db(ref.sum(), sse.sum())
            print(method, f"{db:+.6f} dB edge {edge/max(1, 3*pixels):.6f}",
                  f"{sum(sse<ref)}/{sum(sse>ref)}/{sum(sse==ref)} kept {kept} worse {worse}/{changed}",
                  f"CPU median {elapsed:.3f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--count", type=int, default=48)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--performance", action="store_true")
    args = parser.parse_args()
    if min(args.count, args.limit) < 1 or args.output.suffix.lower() != ".csv":
        parser.error("Use positive counts and a .csv output")
    cv2.setNumThreads(1)
    with D3D11(args.adapter, performance=args.performance, half_flow=args.performance) as gpu:
        print(gpu.adapter, flush=True)
        data = evaluate(gpu, args.directory, cases(args.count, args.shots, args.limit))
    atomic_write(args.output, data.encode())
    report(data)
