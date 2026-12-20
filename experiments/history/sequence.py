"""Feed uninterrupted streams to independent contexts, without ground-truth feedback."""
import argparse
import csv
from contextlib import ExitStack

import cv2
import numpy as np

from experiments.flow15.evaluate import scene
from experiments.flow16.check import misses
from experiments.history.evaluate import SOURCES, configure, metrics, window, contours, flow_grid
from experiments.side11.bench import variants
from pathlib import Path


def yaw(fov):
    # Each adjacent pair of knots spans three source-video frames.
    knots = [-9, -4, 1, 6, 1, -4, -9, -9, -4, 1, 6, 9, 4, -1, -6]
    for i, (a, b) in enumerate(zip(knots, knots[1:])):
        frames = scene(8000 + fov, "yaw", 0, fov, 1920, np.radians(np.linspace(a, b, 4)))
        kind = "stop" if a == b else "reverse" if i and (b-a)*(a-knots[i-1]) < 0 else "move"
        yield kind, frames, b-a


def recorded(root, index, start, n, batches):
    _, path, _ = SOURCES[index]
    cap = cv2.VideoCapture(str(root / path))
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start)
        frames = []
        for _ in range(n*batches + 1):
            ok, im = cap.read()
            if not ok:
                raise ValueError(path)
            im = cv2.resize(im[:im.shape[1]*9//16], (1920, 1080), interpolation=cv2.INTER_AREA)
            frames.append(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
            if len(frames) == n+1:
                yield "clip", frames, None
                frames = frames[-1:]
    finally:
        cap.release()


def check(devices, stream, name, writer, fov=None):
    last = None
    for i, (kind, frames, angle) in enumerate(stream):
        a, b = frames[0], frames[-1]
        n = len(frames)-1
        if i and not np.array_equal(last, a):
            raise ValueError("Discontinuous input")
        last = b
        targets = window(frames)
        edges = [contours(im) for im in frames[1:-1]]
        for mode, gpu in devices.items():
            if not i and mode:
                configure(gpu, mode)
            out = gpu.interpolate_next(b, n) if i else gpu.interpolate_batch(a, b, n)
            if not mode:
                ref = out
            if i == 0 or kind == "stop":
                np.testing.assert_array_equal(out, ref)
            if not i:
                continue
            changed = np.count_nonzero(np.any(out != ref, axis=-1))
            grid = flow_grid(gpu, a.shape, 0)
            geom = [""] * 4 if fov is None else misses(grid, 4, 1920, 1080, angle, fov)
            writer.writerow([name, kind, i, n, mode, *metrics(frames, targets, edges, out),
                             changed, *geom])


def main(args):
    cv2.setNumThreads(3)
    with ExitStack() as stack, (args.folder / "sequence.csv").open("w", newline="") as f:
        devices = {0: stack.enter_context(variants(args.folder, 1, ["base"], False))["base"]}
        for mode in args.modes:
            devices[mode] = stack.enter_context(variants(args.folder, 1, ["history"], False))["history"]
        writer = csv.writer(f)
        writer.writerow("case kind index n mode sse extra missing enter inner exit moving changed center center_bad side side_bad".split())
        for fov in [85, 95]:
            check(devices, yaw(fov), f"yaw/{fov}", writer, fov)
            print(fov, flush=True)
            f.flush()
        for k, start, n in [(0, 50, 3), (1, 24, 4), (2, 288, 6)]:
            name = f"{SOURCES[k][0]}/{start}"
            check(devices, recorded(args.clips, k, start, n, 11), name, writer)
            print(name, flush=True)
            f.flush()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--modes", type=int, nargs="+", default=[21, 22, 31, 33])
    main(p.parse_args())
