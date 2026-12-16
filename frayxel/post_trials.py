"""Measure which fine-grid search trials can reach the correct projected post."""

import argparse
import csv
import io
import tempfile
from contextlib import ExitStack
from pathlib import Path

import numpy as np

from .gpu import D3D11
from .model import atomic_write
from .posts import correspondences, lookup
from .road import render


def coarse_indices(xy, width, height):
    """Nearest, opposite diagonal, and the two remaining coarse cells."""
    fine = xy // 4
    # Fine centres are at 1.5 and 5.5 within an 8-pixel interpolation cell.
    step = 2 * (fine % 2) - 1
    corners = np.array([[0, 0], [1, 1], [1, 0], [0, 1]])
    cells = fine[:, None, :] // 2 + step[:, None, :] * corners
    cells = cells.clip(0, [(width - 1) // 8, (height - 1) // 8])
    return (cells[..., 1] * width + cells[..., 0]) * 8


def trials(prior, coarse):
    """Reconstruct the eight actual trials, plus two hypothetical neighbours."""
    offsets = np.array([[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]])
    local = prior[:, None, :] + offsets
    result = np.concatenate((np.zeros_like(local[:, :1]), local, coarse), axis=1)
    result[prior[:, 0] == 30000] = 0  # Exact static match skips every other trial.
    return result


def read_cells(gpu, a, b, indices, reverse):
    unique, order = np.unique(indices, return_inverse=True)
    start = 6 if reverse else 4
    data = np.empty((len(unique), 2), np.float32)
    for i in range(0, len(unique), 65536):
        features, _ = gpu.samples(a, b, unique[i:i + 65536])
        data[i:i + 65536] = features[:, 0, start:start + 2]
    return data[order.reshape(indices.shape)]


def coverage(probes, a, b, reverse):
    source, target = (b, a) if reverse else (a, b)
    xy, expected, ids = correspondences(source, target)
    fast = np.linalg.norm(expected - xy, axis=1) >= 24
    xy, expected, ids = xy[fast], expected[fast], ids[fast]
    height, width = source[1].shape
    idx = (xy[:, 1] // 4 * width + xy[:, 0] // 4) * 4
    selected, prior = (read_cells(g, a[0], b[0], idx, reverse) for g in probes[:2])
    corners = coarse_indices(xy, width, height)
    coarse = read_cells(probes[2], a[0], b[0], corners, reverse)
    options = trials(prior, coarse)
    if not np.all(np.any(np.all(options[:, :8] == selected[:, None], axis=2), axis=1)):
        raise RuntimeError("Fine-grid winner missing from reconstructed search trials")
    endpoints = xy[:, None] + np.concatenate((selected[:, None], options), axis=1)
    hit = lookup(target[1], endpoints.reshape(-1, 2)).reshape(endpoints.shape[:2]) == ids[:, None]
    close = np.linalg.norm(endpoints - expected[:, None], axis=2) <= 3
    # Per-pixel ceilings ignore the shared decision for a whole 4x4 cell.
    counts = [len(ids)]
    for mask in (hit, close):
        counts.extend(mask[:, region].any(axis=1).sum() for region in
                      (slice(0, 1), slice(1, 7), slice(1, 9), slice(1, 11)))
    return np.array(counts)


def dual_counts(xy, expected, ids, labels, motions):
    """Count each pixel once per metric, even if both paths hit."""
    endpoints = xy[:, None] + motions.reshape(-1, 2, 2)
    hit = lookup(labels, endpoints.reshape(-1, 2)).reshape(-1, 2) == ids[:, None]
    close = np.linalg.norm(endpoints - expected[:, None], axis=2) <= 3
    return [n for mask in (hit, close)
            for n in (mask[:, 0].sum(), mask[:, 1].sum(), mask.any(axis=1).sum())]


def dual_coverage(probes, a, b, reverse):
    source, target = (b, a) if reverse else (a, b)
    xy, expected, ids = correspondences(source, target)
    fast = np.linalg.norm(expected - xy, axis=1) >= 24
    xy, expected, ids = xy[fast], expected[fast], ids[fast]
    idx = xy[:, 1] * source[1].shape[1] + xy[:, 0]
    totals = np.zeros(13, np.int64)
    for i in range(0, len(idx), 65536):
        chunk = slice(i, i + 65536)
        base = probes[0].samples(a[0], b[0], idx[chunk])[0][:, 0]
        pair = probes[1].samples(source[0], target[0], idx[chunk])[0][:, 0]
        start = 2 if reverse else 0
        totals[0] += len(pair)
        for offset, column in ((4, 1), (0, 7)):
            if not np.array_equal(pair[:, offset:offset + 2],
                                  base[:, offset + start:offset + start + 2]):
                raise RuntimeError("Dual probe changed the primary motion")
            totals[column:column + 6] += dual_counts(
                xy[chunk], expected[chunk], ids[chunk], target[1], pair[:, offset:offset + 4])
    return totals


def run(output, width=1280, seed=927, count=16, dual=False, stride=2, reuse=None):
    output = Path(output)
    if output.suffix.lower() != ".csv" or not 1 <= count <= 32:
        raise ValueError("Choose a CSV file and 1 to 32 midpoint groups")
    if stride < 1 or (count - 1) * stride > 62:
        raise ValueError("Choose a positive stride with last midpoint at most 63")
    if width % 16 or not 416 <= width <= 1920:
        raise ValueError("Fine grid requires width divisible by 16 from 416 to 1920")
    if reuse is not None:
        if reuse not in (200, 400, 800) or width <= reuse:
            raise ValueError("Reuse needs a coarse level of 200, 400 or 800 below the input width")
        dual = True
    code = Path(__file__).with_name("midpoint.hlsl").read_text(encoding="utf-8-sig")
    output.parent.mkdir(parents=True, exist_ok=True)
    report = io.StringIO()
    writer = csv.writer(report, lineterminator="\n")
    if dual:
        names = ("winner", "FX_PROBE_DUAL")
        measure = dual_coverage
        fields = [f"{level}_{metric}_{group}" for level in ("grid", "pixel")
                  for metric in ("same", "within3") for group in ("primary", "alternate", "union")]
    else:
        names = ("winner", "FX_PROBE_TRIALS", "FX_PROBE_COARSE")
        measure = coverage
        fields = [f"{metric}_{group}" for metric in ("same", "within3")
                  for group in ("winner", "local", "actual", "four_corners")]
    writer.writerow(["input_hz", "pixels", *fields])
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp, ExitStack() as stack:
        probes = []
        for name in names:
            path = Path(tmp) / (name + ".hlsl")
            extra = "" if name == "winner" else f"#define {name} 1\n"
            if name == "FX_PROBE_DUAL" and reuse is not None:
                extra += f"#define FX_PROBE_REUSE {reuse}\n"
            path.write_text("#define FX_PROBE_FLOW 1\n" + extra + code, encoding="utf8")
            probes.append(stack.enter_context(D3D11(shader=path)))
        print(probes[0].adapter)
        for hz in (30, 60, 120):
            totals = np.zeros(1 + len(fields), np.int64)
            for mid in range(1, 1 + count * stride, stride):
                a, b = (render("fence", mid + sign * 30 / hz, seed, width, track_posts=True)
                        for sign in (-1, 1))
                for reverse in (False, True):
                    totals += measure(probes, a, b, reverse)
            writer.writerow([hz, *totals])
    atomic_write(output, report.getvalue().encode())
    print(report.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--seed", type=int, default=927)
    parser.add_argument("--count", type=int, default=16)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dual", action="store_true", help="Measure independent coarse motion paths")
    mode.add_argument("--reuse", type=int, choices=(200, 400, 800),
                      help="Seed the second path from existing trials at the specified level ceiling")
    parser.add_argument("--stride", type=int, default=2, help="Distance between midpoint indices")
    args = parser.parse_args()
    try:
        run(args.csv, args.width, args.seed, args.count, args.dual, args.stride, args.reuse)
    except (ValueError, OSError, RuntimeError) as error:
        parser.error(str(error))
