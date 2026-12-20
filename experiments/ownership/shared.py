"""Evaluate one fixed shared-frame veto with independent D3D11 contexts."""
import argparse
from contextlib import ExitStack
import csv
from itertools import islice
from pathlib import Path

import cv2
import numpy as np

from experiments.confidence.evaluate import BOXES
from experiments.direction.continuity import measure, stable
from experiments.direction.evaluate import clips, configure, contours, flow_grid, metrics, recorded, window, yaw
from experiments.direction.validate import devices, guards
from experiments.ownership.inspect_grid import rod

FIELDS = "case n mode sse extra missing enter inner exit moving"


def table(stack, folder, name, header):
    f = stack.enter_context((folder / (name + ".csv")).open("w", newline="", buffering=1))
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(header.split())
    return writer


def score(tag, frames, outputs, writer):
    targets = window(frames)
    edges = [contours(im) for im in frames[1:-1]]
    for mode, out in outputs.items():
        writer.writerow([tag, len(frames)-1, mode, *metrics(frames, targets, edges, out)])


def pairs(root, gpus, writer, regions):
    for tag, past, frames in clips(root, [3, 4], 1920, "all"):
        a, b = frames[0], frames[-1]
        n = len(frames)-1
        gpu = gpus[32]
        configure(gpu, 32)
        gpu.interpolate_batch(past, a, n)
        outputs = {m: g.interpolate_batch(a, b, n) for m, g in gpus.items()}
        score(tag, frames, outputs, writer)
        if tag == "gow/68" and n == 3:
            for mode, out in outputs.items():
                for i, pred in enumerate(out, 1):
                    bad = cv2.absdiff(pred, frames[i]).max(axis=2) > 32
                    regions.writerow([mode, 68+i, *(bad[y:y+h, x:x+w].sum()
                                                    for x, y, w, h in BOXES.values())])
            configure(gpu, 32)
            np.testing.assert_array_equal(gpu.interpolate_batch(a, b, n), outputs[31])
            gpu.interpolate_batch(a, np.zeros_like(a), n)
            gpu.interpolate_batch(np.zeros_like(a), a, n)
            np.testing.assert_array_equal(gpu.interpolate_batch(a, b, n), outputs[31])


def streams(root, gpus, writer, quality):
    for key, start, n in [(0, 50, 3), (1, 24, 4), (2, 288, 6), (3, 0, 3)]:
        tag = ("gow", "spider", "skyrim", "yaw")[key]
        stream = yaw(85) if tag == "yaw" else recorded(root, key, start, n, 11)
        configure(gpus[32], 32)
        prev = {}
        for i, (kind, frames, _) in enumerate(stream):
            a, b = frames[0], frames[-1]
            if i and not np.array_equal(last, a):
                raise ValueError("Discontinuous input")
            last = b
            outputs = {}
            for mode, gpu in gpus.items():
                outputs[mode] = gpu.interpolate_next(b, n) if i else gpu.interpolate_batch(a, b, n)
                if tag == "yaw":
                    continue
                g = flow_grid(gpu, a.shape, 0)[2:-2, 2:-2]
                if i:
                    u, v = prev[mode], g[..., :2]
                    if not mode:
                        mask = stable(u, v)
                    writer.writerow([tag, start+i*n, n, mode, *measure(u, v, mask)])
                prev[mode] = -g[..., 2:]
            if not i:
                np.testing.assert_array_equal(outputs[32], outputs[31])
                continue
            if kind == "stop":
                np.testing.assert_array_equal(outputs[32], outputs[0])
            score(f"{tag}/{kind}/{start+i*n}", frames, outputs, quality)


def run(folder, root, adapter):
    with devices(folder, adapter, [31, 32]) as gpus, ExitStack() as stack:
        guards(gpus)

        def output(name, header):
            return table(stack, folder, f"{name}-{adapter}", header)

        configure(gpus[32], 32)
        rod(gpus, output("rod", "mode level pixels foreground background exact_mid"))
        streams(root, gpus, output("boundaries", "case frame n mode cells flip speed delta_sum"),
                output("stream", FIELDS))
        pairs(root, gpus, output("windows", FIELDS), output("regions", "mode frame head shoulder axe"))


def bench(folder, root):
    rng = np.random.default_rng(8031)
    with ExitStack() as stack:
        writer = table(stack, folder, "timing", "case adapter width mode round flow_ms fusion_ms total_ms")
        for adapter in (1, 0):
            with devices(folder, adapter, [31, 32]) as gpus:
                for tag, past, frames in islice(clips(root, [3], 1920, "screen"), 2):
                    for i in range(-6, 24):
                        for mode in rng.permutation(list(gpus)).tolist():
                            gpu = gpus[mode]
                            if mode == 32:
                                configure(gpu, mode)
                            gpu.interpolate_batch(past, frames[0], 3)
                            gpu.interpolate_next(frames[-1], 3)
                            t = gpu.timing
                            if min(t.flow_ms, t.fusion_ms) <= 0:
                                raise RuntimeError("Invalid GPU timestamp")
                            if i >= 0:
                                writer.writerow([tag, adapter, 1920, mode, i, t.flow_ms, t.fusion_ms,
                                                 t.flow_ms + t.fusion_ms])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--timing", action="store_true")
    args = p.parse_args()
    cv2.setNumThreads(3)
    if args.timing:
        bench(args.folder, args.clips)
    else:
        for index in (1, 0):
            run(args.folder, args.clips, index)
