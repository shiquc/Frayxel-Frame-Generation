"""Offline bounds for symmetric midpoint shifts and optional GPU edge comparison."""

import argparse
from collections import Counter
from contextlib import ExitStack
import csv
import io
from itertools import groupby
from pathlib import Path
import tempfile

import cv2
import numpy as np

from .data import triplets
from .fallback import block_indices
from .flow_oracle import flow_blend
from .gpu import D3D11
from .model import GPU_MODEL, atomic_write
from .sequences import contours


RADII = (0, .5, 1, 2, 4)


def endpoints(a, b, xy, displacement):
    """Each ring adds four axial offsets. Keep each endpoint's validity separate."""
    limit = np.array(a.shape[1::-1]) - 1

    def sample(image, coords):
        points = coords.reshape(-1, 16, 2).astype(np.float32)
        rgb = cv2.remap(image, points, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return rgb.reshape(-1, 3).astype(np.float32) / 255

    for radius in RADII:
        offsets = [(0, 0)] if not radius else [(radius, 0), (-radius, 0), (0, radius), (0, -radius)]
        for offset in offsets:
            delta = displacement + np.asarray(offset, dtype=np.float32)
            p, q = xy - delta, xy + delta
            valid_a = ((p >= 0) & (p <= limit)).all(axis=1)
            valid_b = ((q >= 0) & (q <= limit)).all(axis=1)
            yield radius, sample(a, p), sample(b, q), valid_a, valid_b


def coverage(miss, paired, single, error):
    """Partition fixed baseline misses by whether any tested color reaches the target."""
    neither = miss & ~paired & ~single
    return Counter(pair_hit=int((miss & paired).sum()),
                   endpoint_only=int((miss & ~paired & single).sum()),
                   neither=int(neither.sum()), neither_sse=error[neither].sum(dtype=np.float64))


def shared_error(errors, side):
    """Minimize summed RGB SSE per aligned square, with one choice shared by its pixels."""
    if side not in (1, 2, 4):
        raise ValueError("Expected a 1, 2 or 4 pixel side")
    cells = errors.reshape(-1, 4 // side, side, 4 // side, side, errors.shape[-1])
    return cells.sum(axis=(2, 4), dtype=np.float64).min(axis=-1).sum()


def bounds(a, b, target, ids, features, colors, baseline):
    y = target.reshape(-1, 3)[ids].astype(np.float32) / 255
    xy = np.column_stack((ids % a.shape[1], ids // a.shape[1])).astype(np.float32)
    # The probe stores both opposite endpoint offsets relative to the output.
    displacement = .5 * (features[:, 0, 6:8] - features[:, 1, 6:8])
    moving = cv2.absdiff(a, b).reshape(-1, 3)[ids].max(axis=1) > 12
    edge = moving & (contours(target)[1].ravel()[ids] > 0)
    miss = (np.abs(colors[:, :2] - y[:, None]).mean(axis=2) > 24 / 255).all(axis=1)
    errors = [np.square(baseline - y).sum(axis=1)]
    base = errors[0]
    left, right = (im.reshape(-1, 3)[ids].astype(np.float32) / 255 for im in (a, b))
    locked = (np.minimum(left, right).min(axis=1) >= .85) & (abs(left - right).max(axis=1) < .125)
    paired = np.zeros_like(miss)
    single = np.zeros_like(miss)
    rings = endpoints(a, b, xy, displacement)
    for radius, ring in groupby(rings, key=lambda item: item[0]):
        for _, aa, bb, valid_a, valid_b in ring:
            valid = valid_a & valid_b
            mean = .5 * (aa + bb)
            proposal = np.where(valid[:, None], mean, baseline)
            errors.append(np.square(proposal - y).sum(axis=1))
            # Coverage audits the five runtime proposals only. The oracle above
            # also includes half-pixel and wider shifts, without the white lock.
            if radius in (0, 1):
                paired |= valid & ~locked & (abs(mean - y).mean(axis=1) <= 24 / 255)
                for color, inside in ((aa, valid_a), (bb, valid_b)):
                    single |= inside & ~locked & (abs(color - y).mean(axis=1) <= 24 / 255)
        matrix = np.column_stack(errors)
        best = matrix.min(axis=1)
        audit = coverage(miss, paired, single, base) if radius == 1 else {}
        yield radius, Counter(samples=len(ids), both_miss=int(miss.sum()), moving_edges=int(edge.sum()),
                              base_sse=base.sum(dtype=np.float64), pixel_sse=best.sum(dtype=np.float64),
                              tile2_sse=shared_error(matrix, 2), tile4_sse=shared_error(matrix, 4),
                              miss_sse=base[miss].sum(dtype=np.float64),
                              miss_best_sse=best[miss].sum(dtype=np.float64),
                              edge_sse=base[edge].sum(dtype=np.float64),
                              edge_best_sse=best[edge].sum(dtype=np.float64), **audit)


def edge_changes(target, baseline, candidate):
    """Count changed coverage of the same reference pixels, not nearest-edge pairs."""
    reference = contours(target)[0] > 0
    before = contours(baseline)[1] > 0
    after = contours(candidate)[1] > 0
    return Counter(reference=int(reference.sum()), recovered=int((reference & ~before & after).sum()),
                   lost=int((reference & before & ~after).sum()),
                   missed_before=int((reference & ~before).sum()), missed_after=int((reference & ~after).sum()))


def summary(counts):
    result = dict(counts)
    for metric, base in (("pixel", "base"), ("tile2", "base"), ("tile4", "base"),
                         ("miss_best", "miss"), ("edge_best", "edge")):
        total = counts[base + "_sse"]
        result[metric + "_saved_pct"] = 100 * (1 - counts[metric + "_sse"] / total) if total else None
    return result


def diagnose(frames, gpu, output, blocks=1024, seed=4500, candidate=None):
    rng = np.random.default_rng(seed)
    totals = {r: Counter() for r in RADII}
    changes = Counter()
    rows = []
    for name, a, target, b in frames:
        ids = block_indices(*a.shape[:2], rng, blocks)
        features, colors = gpu.samples(a, b, ids)
        baseline = flow_blend(features, colors)[0]
        actual = gpu.interpolate(a, b, flow_only=True)
        if not np.allclose(actual.reshape(-1, 3)[ids], baseline * 255, atol=1, rtol=0):
            raise RuntimeError(f"Flow probe disagrees with GPU output in {name}")
        delta = Counter()
        if candidate is not None:
            delta = edge_changes(target, actual, candidate.interpolate(a, b, flow_only=True))
            changes.update(delta)
        for radius, counts in bounds(a, b, target, ids, features, colors, baseline):
            totals[radius].update(counts)
            rows.append(dict(sample=name, radius=radius, **summary(counts), **delta))
    if not rows:
        raise ValueError("No frames")
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
    writer.writeheader()
    writer.writerows(rows)
    for radius, counts in totals.items():
        writer.writerow(dict(sample="ALL", radius=radius, **summary(counts), **changes))
    atomic_write(output, buffer.getvalue().encode())
    return totals, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--blocks", type=int, default=1024)
    parser.add_argument("--seed", type=int, default=4500)
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--candidate-shader", type=Path, help="Optional flow-only shader for full-frame edge counts")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".csv" or not 1 <= args.blocks <= 4096:
        parser.error("Use a CSV output and 1 to 4096 blocks")
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        probe = Path(tmp) / "shift.hlsl"
        source = GPU_MODEL.with_name("midpoint.hlsl").read_text(encoding="utf-8-sig")
        probe.write_text("#define FX_PROBE_BLEND 1\n" + source, encoding="utf8")
        gpu = stack.enter_context(D3D11(args.adapter, shader=probe, luma8=True))
        candidate = None
        if args.candidate_shader:
            candidate = stack.enter_context(D3D11(args.adapter, shader=args.candidate_shader, luma8=True))
        print(gpu.adapter, flush=True)
        totals, changes = diagnose(triplets(args.root), gpu, args.output, args.blocks, args.seed, candidate)
        for radius, counts in totals.items():
            print(radius, summary(counts))
        if candidate:
            print("Full-frame reference edge coverage", dict(changes))


if __name__ == "__main__":
    main()
