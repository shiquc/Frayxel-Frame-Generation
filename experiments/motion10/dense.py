"""Full-frame follow-up on one additional window per regression category."""

import argparse
import csv
import io
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from experiments.coverage.compare import window
from experiments.coverage.diagnose import flow_grid
from frayxel.batch_benchmark import windows
from frayxel.batch_sequence import frame_errors
from frayxel.gpu import D3D11
from frayxel.model import atomic_write
from .evaluate import gain_db
from .gate import load
from .visibility import SIZE, decide, options


def render(a, b, base, grid, step, model):
    h, w = a.shape[:2]
    result = base.copy()
    for start in range(0, h*w, 65536):
        idx = np.arange(start, min(start+65536, h*w), dtype=np.int32)
        xy = np.column_stack((idx % w, idx//w))
        for i, (_, left, right) in enumerate(options(a, b, base, grid, step, xy)):
            left_mask, right_mask = decide(model, left, right)
            dst = result[i].reshape(-1, 3)
            dst[idx[left_mask]] = left[1][left_mask]
            dst[idx[right_mask]] = right[1][right_mask]
    return result


def followup(shots):
    # Second of five evenly spaced windows in the first shot of each category.
    for group in sorted(p for p in shots.iterdir() if p.is_dir()):
        shot = min(p for p in group.iterdir() if p.is_dir())
        stream = windows(shot, 5)
        next(stream)
        name, frames = next(stream)
        yield (shot.relative_to(shots)/name).as_posix(), frames


def evaluate(gpu, model, shots):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(("case", "base_sse", "trial_sse", "base_edge", "trial_edge", "pixels", "cpu_ms"))
    level = int(gpu.half_flow)
    for name, frames in followup(shots):
        a, b = frames[0], frames[-1]
        base = gpu.interpolate_batch(a, b, 4)
        grid = flow_grid(gpu, a.shape, level)
        start = perf_counter()
        trial = render(a, b, base, grid, 4 << level, model)
        elapsed = 1000*(perf_counter()-start)
        batch = window(frames)
        rows = [list(frame_errors(batch, value)) for value in (base, trial)]
        old, new = [sum(r[8] for r in part) for part in rows]
        before, after = [sum(r[5] for r in part) for part in rows]
        pixels = sum(r[4] for r in rows[0])
        writer.writerow((name, old, new, before, after, pixels, elapsed))
        db = gain_db(old, new)
        print(name, f"{db:+.5f} dB, edge change {(after-before)/max(1, 3*pixels):+.5f}, "
              f"{elapsed:.1f} ms", flush=True)
    return output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("shots", type=Path)
    parser.add_argument("--adapter", type=int, default=-1)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    model = load(args.directory / "side.npz", SIZE)
    for fast, profile in ((False, "standard"), (True, "performance")):
        with D3D11(args.adapter, performance=fast, half_flow=fast) as gpu:
            print(profile, gpu.adapter, flush=True)
            data = evaluate(gpu, model, args.shots)
            atomic_write(args.directory / f"dense-{profile}.csv", data.encode())
