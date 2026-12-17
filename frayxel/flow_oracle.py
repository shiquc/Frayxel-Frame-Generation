"""Offline error bounds for changing the weights of the current GPU flow-only blend."""

import argparse
import csv
import io
import tempfile
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .candidates import dot, minimum_squared_error
from .data import triplets
from .gpu import D3D11
from .model import GPU_MODEL, atomic_write
from .sequences import contours


def flow_blend(features, colors):
    """Reconstruct the unquantized blend from FX_PROBE_BLEND records."""
    left, right, raw = colors.transpose(1, 0, 2)
    ea, eb = features[:, 0, 4:6].T
    diff = eb - ea
    bias = .175 * (np.clip(4 * diff, -1, 1) + diff / (ea + eb + .04))
    warped = (left + right) * .5 + bias[:, None] * (left - right)
    separation = np.linalg.norm(features[:, :, 6:8].sum(axis=1), axis=1)
    miss = np.maximum(features[:, :, 2].max(axis=1), .25 * separation)
    error = np.minimum(ea, eb)
    limit = .10 + .40 * np.clip(.5 * miss + 2 * error - .25, 0, 1)
    fallback = (limit * np.minimum(1, 4 * error) * np.minimum(1, miss))[:, None]
    return warped + fallback * (raw - warped), warped, fallback


def segment_error(a, b, target):
    """One shared RGB weight per pixel, constrained to the segment [a, b]."""
    edge = b - a
    offset = target - a
    norm = dot(edge, edge)
    t = np.divide(dot(offset, edge), norm, out=np.zeros_like(norm), where=norm > 0)
    residual = offset - np.clip(t, 0, 1)[:, None] * edge
    return dot(residual, residual)


def bounds(features, colors, target):
    colors = np.asarray(colors, dtype=np.float64)
    flow, warped, fallback = flow_blend(np.asarray(features, dtype=np.float64), colors)
    left, right, raw = colors.transpose(1, 0, 2)
    # The pure path uses all three colors, including clamped samples. The
    # probe repurposes the model's validity fields for endpoint offsets.
    valid = np.zeros((len(colors), 2), dtype=bool)
    errors = dict(flow=dot(flow - target, flow - target),
                  direction=segment_error(left + fallback * (raw - left),
                                          right + fallback * (raw - right), target),
                  fallback=segment_error(warped, raw, target),
                  joint=minimum_squared_error(colors, target, valid))
    return flow, errors


def measure(gpu, a, mid, b, indices):
    features, colors = gpu.samples(a, b, indices)
    target = mid.reshape(-1, 3)[indices].astype(np.float64) / 255
    flow, errors = bounds(features, colors, target)
    actual = gpu.interpolate(a, b, flow_only=True).reshape(-1, 3)[indices]
    if not np.allclose(flow * 255, actual, rtol=0, atol=1):
        raise RuntimeError("Flow probe disagrees with GPU output. Check the DLL and shader versions.")
    moving = cv2.bitwise_not(cv2.inRange(cv2.absdiff(a, b), (0, 0, 0), (12, 12, 12)))
    edge = cv2.bitwise_and(moving, contours(mid)[1]).ravel()[indices] > 0
    return {scope: Counter(samples=int(mask.sum()), **{k: v[mask].sum() for k, v in errors.items()})
            for scope, mask in (("frame", np.ones(len(indices), dtype=bool)), ("moving_edge", edge))}


def summary(counts):
    total = counts["flow"]
    return {**counts, **{key + "_saved_pct": 100 * (1 - counts[key] / total) if total else None
                         for key in ("direction", "fallback", "joint")}}


def diagnose(frames, gpu, output, samples=24576, seed=43):
    if not 1 <= samples <= 65536:
        raise ValueError("Expected 1 to 65536 samples per frame")
    rng = np.random.default_rng(seed)
    rows = io.StringIO()
    writer = None
    totals = {"frame": Counter(), "moving_edge": Counter()}
    for name, a, mid, b in frames:
        count = mid.size // 3
        indices = rng.choice(count, min(count, samples), replace=False)
        for scope, counts in measure(gpu, a, mid, b, indices).items():
            row = dict(name=name, scope=scope, **summary(counts))
            if writer is None:
                writer = csv.DictWriter(rows, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            totals[scope].update(counts)
    if writer is None:
        raise ValueError("No frames")
    for scope, counts in totals.items():
        writer.writerow(dict(name="ALL", scope=scope, **summary(counts)))
    atomic_write(output, rows.getvalue().encode())
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--samples", type=int, default=24576)
    parser.add_argument("--seed", type=int, default=43)
    parser.add_argument("--adapter", type=int, default=-1)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".csv":
        parser.error("Use a .csv output path")
    with tempfile.TemporaryDirectory() as tmp:
        shader = Path(tmp) / "flow_oracle.hlsl"
        source = GPU_MODEL.with_name("midpoint.hlsl").read_text(encoding="utf-8-sig")
        shader.write_text("#define FX_PROBE_BLEND 1\n" + source, encoding="utf8")
        with D3D11(args.adapter, shader=shader, luma8=True) as gpu:
            print(gpu.adapter, "flow-only, luma8")
            totals = diagnose(triplets(args.root), gpu, args.output, args.samples, args.seed)
            for scope, counts in totals.items():
                print(scope, summary(counts))


if __name__ == "__main__":
    main()
