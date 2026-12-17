"""Audit the experimental motion selector against projected post identities."""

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


GATES = {"cost": 2, "faster": 4, "limit": 8, "cycle": 16, "margin": 32}
ALL = 1 | sum(GATES.values())


def selections(flags):
    """Cumulative decisions and the extra pixels allowed by removing just one test."""
    yield "visible", np.ones(len(flags), bool)
    required = 1
    yield "distinct", (flags & required) == required
    for name, bit in GATES.items():
        required |= bit
        yield "after_" + name, (flags & required) == required
    for name, bit in GATES.items():
        yield "only_failed_" + name, flags == (ALL ^ bit)


def outcomes(flags, hits, close):
    primary, alternate = hits.T
    for name, mask in selections(flags):
        yield name, np.array([mask.sum(), (mask & ~primary & alternate).sum(),
                              (mask & primary & ~alternate).sum(),
                              (mask & primary & alternate).sum(),
                              (mask & ~primary & ~alternate).sum(),
                              *(mask[:, None] & close).sum(axis=0)], dtype=np.int64)


def inspect(gpu, source, target, ceiling):
    xy, expected, ids = correspondences(source, target)
    fast = np.linalg.norm(expected - xy, axis=1) >= 24
    xy, expected, ids = xy[fast], expected[fast], ids[fast]
    width = source[1].shape[1]
    scale = 1
    while (width + scale - 1) // scale > ceiling:
        scale *= 2
    # Read each coarse cell once. Each visible pixel still gets its own label.
    step = 4 * scale
    indices = (xy[:, 1] // step * width + xy[:, 0] // step) * step
    unique, inverse = np.unique(indices, return_inverse=True)
    data = np.empty((len(unique), 2, 8), np.float32)
    for i in range(0, len(unique), 65536):
        data[i:i + 65536] = gpu.samples(source[0], target[0], unique[i:i + 65536])[0]
    if not np.all(data[:, 1, 3] == 731):
        raise RuntimeError("Missing gate records. Set FRAYXEL_DLL to the frayxel_probe build")
    if not np.all(data[:, 1, 1] == (width + scale - 1) // scale):
        raise RuntimeError("Unexpected pyramid level")
    flags = data[inverse, 1, 0].astype(np.uint8)
    points = xy[:, None] + scale * data[inverse, 0, 4:].reshape(-1, 2, 2)
    hits = lookup(target[1], points.reshape(-1, 2)).reshape(-1, 2) == ids[:, None]
    close = np.linalg.norm(points - expected[:, None], axis=2) <= 3
    return outcomes(flags, hits, close)


def run(output, width=960, seed=42, count=6, stride=4):
    output = Path(output)
    if output.suffix.lower() != ".csv" or width % 16 or not 800 < width <= 1920:
        raise ValueError("Choose a CSV and a width divisible by 16 from 816 to 1920")
    if not 1 <= count <= 32 or stride < 1 or (count - 1) * stride > 62:
        raise ValueError("Use 1–32 groups, positive stride and last midpoint at most 63")
    output.parent.mkdir(parents=True, exist_ok=True)
    report = io.StringIO()
    writer = csv.writer(report, lineterminator="\n")
    writer.writerow(["input_hz", "ceiling", "stage", "pixels", "gain", "harm", "both",
                     "neither", "primary_within3", "alternate_within3"])
    code = "\n".join(Path(__file__).with_name(file).read_text(encoding="utf-8-sig")
                     for file in ("midpoint.hlsl", "gate_probe.hlsl"))
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp, ExitStack() as stack:
        probes = {}
        for level in (400, 800):
            shader = Path(tmp) / f"gates-{level}.hlsl"
            shader.write_text("#define FX_PROBE_FLOW 1\n#define FX_PROBE_REUSE 200\n"
                              f"#define FX_PROBE_GATES {level}\n" + code, encoding="utf8")
            probes[level] = stack.enter_context(D3D11(shader=shader))
        print(probes[400].adapter)
        for hz in (30, 60):
            totals = {}
            for mid in range(1, 1 + count * stride, stride):
                a, b = (render("fence", mid + sign * 30 / hz, seed, width, track_posts=True)
                        for sign in (-1, 1))
                for level, gpu in probes.items():
                    for source, target in ((a, b), (b, a)):
                        for stage, row in inspect(gpu, source, target, level):
                            key = level, stage
                            totals[key] = totals.get(key, 0) + row
            for key, row in totals.items():
                writer.writerow([hz, *key, *row])
    atomic_write(output, report.getvalue().encode())
    print(report.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--count", type=int, default=6)
    parser.add_argument("--stride", type=int, default=4)
    args = parser.parse_args()
    try:
        run(args.csv, args.width, args.seed, args.count, args.stride)
    except (ValueError, OSError, RuntimeError) as error:
        parser.error(str(error))
