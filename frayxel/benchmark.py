"""Alternating 1080p GPU timestamp benchmark for two compatible shader/model pairs."""

import argparse
import csv
import ctypes as ct
import io
from pathlib import Path

import cv2
import numpy as np

from .data import read_rgb
from .gpu import D3D11, Timing
from .model import GPU_MODEL, SHAPES, atomic_write, load_model


def load_pairs(root, limit):
    paths = sorted(Path(root).rglob("a.png"))
    if not paths or limit < 1:
        raise ValueError("Need a positive limit and at least one pair")
    pairs = []
    for index in np.linspace(0, len(paths) - 1, min(len(paths), limit), dtype=int):
        a = paths[index]
        frames = [read_rgb(p) for p in (a, a.with_name("b.png"))]
        if any(im.shape != (1080, 1920, 3) for im in frames):
            raise ValueError(f"Expected 1920x1080 inputs in {a.parent}")
        pairs.append((a.parent.relative_to(root).as_posix(),
                      *(cv2.cvtColor(im, cv2.COLOR_RGB2RGBA) for im in frames)))
    return pairs


def schedule(count, reverse):
    # Each image appears in both ABBA and BAAB order, including odd set sizes.
    for sweep in range(2):
        for i in range(count):
            order = (0, 1, 1, 0) if (sweep + i + reverse) % 2 == 0 else (1, 0, 0, 1)
            yield count - i - 1 if reverse else i, order


def percentiles(samples):
    samples = np.asarray(samples, dtype=np.float64)
    if samples.ndim != 2 or samples.shape[1] != 2 or not len(samples):
        raise ValueError("Expected pairs of flow and fusion times")
    if not np.isfinite(samples).all() or np.any(samples <= 0):
        raise ValueError("Invalid GPU timestamp, repeat the measurement")
    return np.percentile(np.column_stack((samples, samples.sum(axis=1))), [50, 95], axis=0)


def benchmark(pairs, baseline_shader, baseline_model, candidate_model, adapter, output,
              *, candidate_shader=None, baseline_luma8=False, baseline_luma_mixed=False,
              candidate_luma8=False, candidate_luma_mixed=False):
    if not pairs:
        raise ValueError("No input pairs")
    for _, a, b in pairs:
        for frame in (a, b):
            if frame.shape != (1080, 1920, 4) or frame.dtype != np.uint8 or not frame.flags.c_contiguous:
                raise ValueError("Expected contiguous RGBA8 1080p inputs")
    weights = []
    for path in (baseline_model, candidate_model):
        model = load_model(path)
        weights.append(np.concatenate([model[k].ravel() for k in SHAPES]))
    result = np.empty_like(pairs[0][1])
    rows = io.StringIO()
    writer = csv.writer(rows)
    writer.writerow(["round", "mode", "sample", "version", "flow_ms", "fusion_ms", "total_ms"])
    passed = True
    with D3D11(adapter, shader=baseline_shader, luma8=baseline_luma8, luma_mixed=baseline_luma_mixed) as old, D3D11(
            adapter, shader=candidate_shader, luma8=candidate_luma8, luma_mixed=candidate_luma_mixed) as new:
        if old.adapter != new.adapter:
            raise RuntimeError("Adapter mismatch")
        print(f"{old.adapter}, {len(pairs)} pairs, flow / fusion / total in ms")

        def call(i, version, pure):
            gpu = (old, new)[version]
            _, a, b = pairs[i]
            timing = Timing(-1, -1)
            params = None if pure else weights[version].ctypes.data
            if gpu.lib.fxMidpoint(gpu.handle, 1920, 1080, a.ctypes.data, b.ctypes.data,
                                  params, result.ctypes.data, ct.byref(timing)):
                gpu._fail()
            return timing.flow_ms, timing.fusion_ms

        for reverse in (False, True):
            for pure in (reverse, not reverse):
                mode = "flow" if pure else "ai"
                for j in range(56):
                    for version in (0, 1):
                        call(j % len(pairs), version, pure)
                times = [[], []]
                for i, order in schedule(len(pairs), reverse):
                    for version in order:
                        flow, fusion = call(i, version, pure)
                        times[version].append((flow, fusion))
                        writer.writerow([1 + reverse, mode, pairs[i][0],
                                         ("baseline", "candidate")[version], flow, fusion, flow + fusion])
                base, candidate = map(percentiles, times)
                delta = candidate[1, 2] - base[1, 2]
                budget = min(0.10, 0.03 * base[1, 2])
                passed &= bool(delta <= budget)
                print(f"round {1 + reverse} {mode}, n={len(times[0])} per version")
                for label, stats in (("baseline", base), ("candidate", candidate)):
                    print(label, "P50", stats[0].round(4), "P95", stats[1].round(4))
                print(f"P95 delta={delta:+.4f} budget={budget:.4f} pass={delta <= budget}", flush=True)
    atomic_write(output, rows.getvalue().encode())
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--baseline-shader", required=True, type=Path)
    parser.add_argument("--candidate-shader", type=Path, help="Candidate HLSL (default: bundled midpoint.hlsl)")
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--candidate", type=Path, default=GPU_MODEL)
    for side in ("baseline", "candidate"):
        precision = parser.add_mutually_exclusive_group()
        precision.add_argument(f"--{side}-luma8", action="store_true", help=f"Use 8-bit luminance on the {side}")
        precision.add_argument(f"--{side}-luma-mixed", action="store_true", help=f"Use mixed luminance on the {side}")
    parser.add_argument("--limit", type=int, default=48)
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.csv.suffix.lower() != ".csv":
            raise ValueError("Use a .csv output path")
        ok = benchmark(load_pairs(args.root, args.limit), args.baseline_shader, args.baseline,
                       args.candidate, args.adapter, args.csv, candidate_shader=args.candidate_shader,
                       baseline_luma8=args.baseline_luma8, baseline_luma_mixed=args.baseline_luma_mixed,
                       candidate_luma8=args.candidate_luma8,
                       candidate_luma_mixed=args.candidate_luma_mixed)
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        parser.error(str(error))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
