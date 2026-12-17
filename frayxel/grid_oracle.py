"""Measure how often neighboring motion cells cover a fixed set of midpoint misses."""

import argparse
from collections import Counter
import csv
import io
from pathlib import Path
import tempfile

import cv2
import numpy as np

from .data import triplets
from .fallback import block_indices
from .flow_oracle import flow_blend
from .gpu import D3D11
from .model import GPU_MODEL, atomic_write
from .shift_oracle import endpoints


SPANS = (0, 8, 16)


def grid_indices(ids, height, width):
    """Gather from the same clamped motion cells as a 4x4 compute pass."""
    first = ids[::16]
    x, y = first % width, first // width
    offsets = [(0, 0)]
    for r in SPANS[1:]:
        offsets.extend(((-r, 0), (r, 0), (0, -r), (0, r)))
    return np.column_stack([np.clip(y + v, 0, height - 1) * width + np.clip(x + u, 0, width - 1)
                            for u, v in offsets])


def half_vectors(grid):
    """Put A→B and B→A vectors in a common orientation, relative to the midpoint."""
    directions = grid.reshape(len(grid), -1, 2, 2)
    signed = directions * np.array([.5, -.5], np.float32)[None, None, :, None]
    return signed.reshape(len(grid), -1, 2)


def close_color(color, target):
    return np.abs(color - target).mean(axis=-1) <= 24 / 255


def unresolved(a, b, xy, displacement, target, miss, locked):
    """Exactly the center and four integer shifts audited in round 45."""
    remaining = miss.copy()
    for radius, left, right, va, vb in endpoints(a, b, xy, displacement):
        if radius > 1:
            break
        if radius == .5:
            continue
        hit = ((va & close_color(left, target)) | (vb & close_color(right, target))
               | (va & vb & close_color(.5 * (left + right), target)))
        remaining &= ~(hit & ~locked)
    return remaining


def evaluate(a, b, xy, target, baseline, grid, remaining, locked):
    """Use reference colors only for offline scoring. Each row adds the next ring."""
    def sample(image, coords):
        data = cv2.remap(image, coords.reshape(-1, 16, 2).astype(np.float32), None,
                         cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return data.reshape(-1, 3).astype(np.float32) / 255

    def error(color):
        return np.square(color - target).sum(axis=1)

    def tiles(values):
        return values.reshape(-1, 16).sum(axis=1, dtype=np.float64)

    limit = np.array(a.shape[1::-1]) - 1
    base = error(baseline)
    pair_block = tiles(base)
    any_block = pair_block.copy()
    paired = np.zeros_like(remaining)
    single = np.zeros_like(remaining)
    vectors = half_vectors(grid)
    if vectors.shape != (len(xy) // 16, 18, 2):
        raise ValueError("Expected two directions at each of nine cells per 4x4 block")
    for index, vector in enumerate(vectors.transpose(1, 0, 2), 1):
        delta = np.repeat(vector, 16, axis=0)
        p, q = xy - delta, xy + delta
        va = ((p >= 0) & (p <= limit)).all(axis=1) & ~locked
        vb = ((q >= 0) & (q <= limit)).all(axis=1) & ~locked
        left, right = sample(a, p), sample(b, q)
        mean = .5 * (left + right)
        paired |= va & vb & close_color(mean, target)
        single |= (va & close_color(left, target)) | (vb & close_color(right, target))
        pair_block = np.minimum(pair_block, tiles(np.where(va & vb, error(mean), base)))
        # Select one common color source per block. Never combine the separate
        # per-pixel minima to claim an attainable shared decision.
        any_block = np.minimum.reduce((any_block, pair_block, tiles(np.where(va, error(left), base)),
                                       tiles(np.where(vb, error(right), base))))
        if index in (2, 10, 18):
            absent = remaining & ~paired & ~single
            yield index, Counter(samples=len(base), base_sse=tiles(base).sum(),
                                 paired_sse=pair_block.sum(), any_sse=any_block.sum(),
                                 unresolved=int(remaining.sum()), pair_hit=int((remaining & paired).sum()),
                                 endpoint_only=int((remaining & single & ~paired).sum()),
                                 still_missing=int(absent.sum()), missing_sse=base[absent].sum(dtype=np.float64),
                                 unresolved_sse=base[remaining].sum(dtype=np.float64))


def measure(a, mid, b, ids, features, colors, grid):
    xy = np.column_stack((ids % a.shape[1], ids // a.shape[1])).astype(np.float32)
    left, target, right = (im.reshape(-1, 3)[ids].astype(np.float32) / 255 for im in (a, mid, b))
    locked = (np.minimum(left, right).min(axis=1) >= .85) & (abs(left - right).max(axis=1) < .125)
    miss = ~close_color(colors[:, :2], target[:, None]).any(axis=1)
    d = .5 * (features[:, 0, 6:8] - features[:, 1, 6:8])
    remaining = unresolved(a, b, xy, d, target, miss, locked)
    return evaluate(a, b, xy, target, flow_blend(features, colors)[0], grid, remaining, locked)


def summary(counts):
    result = dict(counts)
    for kind in ("paired", "any"):
        base = counts["base_sse"]
        result[kind + "_saved_pct"] = 100 * (1 - counts[kind + "_sse"] / base) if base else None
    count = counts["unresolved"]
    result["covered_pct"] = 100 * (1 - counts["still_missing"] / count) if count else None
    return result


def diagnose(frames, probe, field, output, blocks=1024, seed=4500):
    rng = np.random.default_rng(seed)
    totals = {n: Counter() for n in (2, 10, 18)}
    buffer = io.StringIO()
    writer = None
    for name, a, mid, b in frames:
        ids = block_indices(*a.shape[:2], rng, blocks)
        features, colors = probe.samples(a, b, ids)
        actual = probe.interpolate(a, b, flow_only=True).reshape(-1, 3)[ids]
        if not np.allclose(flow_blend(features, colors)[0] * 255, actual, rtol=0, atol=1):
            raise RuntimeError(f"Flow probe disagrees with GPU output in {name}")
        locations = grid_indices(ids, *a.shape[:2])
        vectors, _ = field.samples(a, b, locations.ravel())
        grid = vectors[:, 0, 4:8].reshape(len(locations), 9, 4)
        for n, counts in measure(a, mid, b, ids, features, colors, grid):
            row = dict(sample=name, candidates=n, **summary(counts))
            if writer is None:
                writer = csv.DictWriter(buffer, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            totals[n].update(counts)
    if writer is None:
        raise ValueError("No frames")
    for n, counts in totals.items():
        writer.writerow(dict(sample="ALL", candidates=n, **summary(counts)))
    atomic_write(output, buffer.getvalue().encode())
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--blocks", type=int, default=1024)
    parser.add_argument("--seed", type=int, default=4500)
    parser.add_argument("--adapter", type=int, default=-1)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".csv" or not 1 <= args.blocks <= 4096:
        parser.error("Use a CSV output and 1 to 4096 blocks")
    with tempfile.TemporaryDirectory() as tmp:
        source = GPU_MODEL.with_name("midpoint.hlsl").read_text(encoding="utf-8-sig")
        blend = Path(tmp) / "blend.hlsl"
        grid = Path(tmp) / "grid.hlsl"
        blend.write_text("#define FX_PROBE_BLEND 1\n" + source, encoding="utf8")
        grid.write_text("#define FX_PROBE_BLEND 1\n#define FX_PROBE_FLOW 1\n" + source, encoding="utf8")
        with (D3D11(args.adapter, shader=blend, luma8=True) as probe,
              D3D11(args.adapter, shader=grid, luma8=True) as field):
            print(probe.adapter, flush=True)
            totals = diagnose(triplets(args.root), probe, field, args.output, args.blocks, args.seed)
            for n, counts in totals.items():
                print(n, summary(counts))


if __name__ == "__main__":
    main()
