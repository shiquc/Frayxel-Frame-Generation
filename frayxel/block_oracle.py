"""Offline upper bound for choosing default or performance RGB per 4x4 block."""

import argparse
import csv
import io
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from .core import validate
from .data import triplets
from .gpu import D3D11
from .model import GPU_MODEL, atomic_write, load_model


def block_errors(image, target):
    validate(image, target)
    h, w = target.shape[:2]
    diff = np.subtract(image, target, dtype=np.int32)
    np.square(diff, out=diff)
    # Partial blocks contain only real pixels. Maximum full block SSE is 3,121,200.
    rows = np.add.reduceat(diff.sum(axis=2, dtype=np.int32), np.arange(0, h, 4), axis=0)
    return np.add.reduceat(rows, np.arange(0, w, 4), axis=1)


def measure(fast, default, target):
    errors = block_errors(fast, target)
    other = block_errors(default, target)
    delta = (errors - other).ravel()
    gains = np.maximum(delta, 0)
    counts = Counter(frames=1, blocks=delta.size, default_wins=int((delta > 0).sum()),
                     fast_wins=int((delta < 0).sum()), fast_sse=int(errors.sum(dtype=np.int64)),
                     default_sse=int(other.sum(dtype=np.int64)), gain=int(gains.sum(dtype=np.int64)))
    # Each frame has its own budget. Never spend spare slots on harmful switches.
    limits = [(delta.size * pct + 99) // 100 for pct in (1, 5, 10)]
    gains.partition([-n for n in limits])
    for pct, n in zip((1, 5, 10), limits):
        counts[f"top{pct}"] = int(gains[-n:].sum(dtype=np.int64))
    return counts


def summary(counts):
    def percent(value, total):
        return round(100 * value / total, 5) if total else None

    return dict(counts, oracle_sse=counts["fast_sse"] - counts["gain"],
                default_win_pct=percent(counts["default_wins"], counts["blocks"]),
                fast_win_pct=percent(counts["fast_wins"], counts["blocks"]),
                saved_pct=percent(counts["gain"], counts["fast_sse"]),
                **{f"top{p}_share_pct": percent(counts[f"top{p}"], counts["gain"])
                   for p in (1, 5, 10)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--adapter", type=int, default=-1)
    args = parser.parse_args()
    shots = defaultdict(Counter)
    total = Counter()
    model = load_model(GPU_MODEL)
    with D3D11(args.adapter, performance=True) as fast, D3D11(args.adapter) as default:
        if fast.adapter != default.adapter:
            raise RuntimeError("Adapter mismatch")
        print(fast.adapter, flush=True)
        for name, a, target, b in triplets(args.root):
            counts = measure(fast.interpolate(a, b, model), default.interpolate(a, b, model), target)
            shots[Path(name).parent.as_posix()].update(counts)
            total.update(counts)
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["shot", *summary(total)])
    writer.writeheader()
    for shot, counts in [*shots.items(), ("ALL", total)]:
        writer.writerow(dict(shot=shot, **summary(counts)))
    atomic_write(args.output, output.getvalue().encode())
    print(output.getvalue())


if __name__ == "__main__":
    main()
