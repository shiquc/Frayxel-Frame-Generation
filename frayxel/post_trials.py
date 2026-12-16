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


def run(output, width=1280, seed=927, count=16):
    output = Path(output)
    if output.suffix.lower() != ".csv" or not 1 <= count <= 32:
        raise ValueError("Choose a CSV file and 1 to 32 midpoint groups")
    if width % 16 or not 416 <= width <= 1920:
        raise ValueError("Fine grid requires width divisible by 16 from 416 to 1920")
    code = Path(__file__).with_name("midpoint.hlsl").read_text(encoding="utf-8-sig")
    output.parent.mkdir(parents=True, exist_ok=True)
    report = io.StringIO()
    writer = csv.writer(report, lineterminator="\n")
    writer.writerow(["input_hz", "pixels", *[f"{metric}_{group}" for metric in ("same", "within3")
                                             for group in ("winner", "local", "actual", "four_corners")]])
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp, ExitStack() as stack:
        probes = []
        for name in ("winner", "FX_PROBE_TRIALS", "FX_PROBE_COARSE"):
            path = Path(tmp) / (name + ".hlsl")
            extra = "" if name == "winner" else f"#define {name} 1\n"
            path.write_text("#define FX_PROBE_FLOW 1\n" + extra + code, encoding="utf8")
            probes.append(stack.enter_context(D3D11(shader=path)))
        print(probes[0].adapter)
        for hz in (30, 60, 120):
            totals = np.zeros(9, np.int64)
            for mid in range(1, count * 2, 2):
                a, b = (render("fence", mid + sign * 30 / hz, seed, width, track_posts=True)
                        for sign in (-1, 1))
                for reverse in (False, True):
                    totals += coverage(probes, a, b, reverse)
            writer.writerow([hz, *totals])
    atomic_write(output, report.getvalue().encode())
    print(report.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--seed", type=int, default=927)
    parser.add_argument("--count", type=int, default=16)
    args = parser.parse_args()
    try:
        run(args.csv, args.width, args.seed, args.count)
    except (ValueError, OSError, RuntimeError) as error:
        parser.error(str(error))
