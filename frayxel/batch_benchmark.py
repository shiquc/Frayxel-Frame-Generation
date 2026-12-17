"""Check intermediate times using pairs of adjacent A/mid/B triplets."""

import argparse
import csv
import io
from pathlib import Path

import cv2
import numpy as np

from .data import read_rgb
from .gpu import D3D11
from .model import atomic_write


def windows(root, limit):
    """Select five-frame windows within each shot, checking the shared endpoint."""
    if limit < 1:
        raise ValueError("Expected at least one window per shot")
    shots = {}
    for path in sorted(Path(root).rglob("a.png")):
        frame = path.parent
        shots.setdefault(frame.parent, []).append(frame)
    if not shots:
        raise ValueError("No triplets found")
    for shot, paths in shots.items():
        paths.sort(key=lambda p: int(p.name))
        if len(paths) < 2:
            raise ValueError(f"Need at least two triplets in {shot}")
        for i in np.linspace(0, len(paths) - 2, min(len(paths) - 1, limit), dtype=int):
            x, y = paths[i:i+2]
            frames = [read_rgb(x / name) for name in ("a.png", "mid.png", "b.png")]
            if int(y.name) != int(x.name) + 2 or not np.array_equal(frames[-1], read_rgb(y / "a.png")):
                raise ValueError(f"Discontinuous triplets at {y}")
            frames.extend(read_rgb(y / name) for name in ("mid.png", "b.png"))
            if any(f.shape != frames[0].shape for f in frames):
                raise ValueError(f"Inconsistent dimensions at {x}")
            yield x.relative_to(root).as_posix(), frames


def measure(gpu, frames):
    for n in (2, 3, 4):
        a, b = frames[0], frames[n]
        batch = gpu.interpolate_batch(a, b, n)
        reverse = gpu.interpolate_batch(b, a, n)[::-1]
        if n != 3 and not np.array_equal(batch[n//2-1], gpu.interpolate(a, b, flow_only=True)):
            raise RuntimeError("Batch center differs from pure-flow midpoint")
        for i, (im, rev) in enumerate(zip(batch, reverse), 1):
            truth = frames[i]
            blend = cv2.addWeighted(a, (n-i)/n, b, i/n, 0)
            yield (n, i, im.size, round(cv2.norm(im, truth, cv2.NORM_L2SQR)),
                   round(cv2.norm(blend, truth, cv2.NORM_L2SQR)), int(cv2.norm(im, rev, cv2.NORM_INF)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--limit", type=int, default=8, help="Windows per shot")
    parser.add_argument("--adapter", type=int, default=-1)
    args = parser.parse_args()
    stream = io.StringIO()
    out = csv.writer(stream)
    out.writerow(("window", "multiplier", "step", "channels", "sse", "blend_sse", "reverse_max"))
    with D3D11(args.adapter, luma8=True) as gpu:
        for key, frames in windows(args.root, args.limit):
            for row in measure(gpu, frames):
                out.writerow((key, *row))
    atomic_write(args.csv, stream.getvalue().encode("utf-8"))


if __name__ == "__main__":
    main()
