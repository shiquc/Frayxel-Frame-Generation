"""Known camera geometry, independently moving foregrounds and randomized GPU timing."""
import argparse
from contextlib import ExitStack, contextmanager
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.direction.evaluate import clips, configure, flow_grid, variants
from experiments.layers.evaluate import geometry
from experiments.layers.track import inspect_grid, track


@contextmanager
def devices(folder, adapter, modes):
    # Separate instances retain their textures during randomized timing.
    with ExitStack() as stack:
        gpus = {0: stack.enter_context(variants(folder, adapter, ["base"], False))["base"]}
        for mode in modes:
            gpu = stack.enter_context(variants(folder, adapter, ["direction"], False))["direction"]
            configure(gpu, mode)
            gpus[mode] = gpu
        yield gpus


def guards(gpus):
    a = np.random.default_rng(8002).integers(64, 160, (361, 641, 3), dtype=np.uint8)
    b = np.roll(a, 28, axis=1)
    dark = np.zeros_like(a)
    for mode, gpu in gpus.items():
        cut = gpu.interpolate_batch(dark, a, 3)
        np.testing.assert_array_equal(cut, [dark, a])
        np.testing.assert_array_equal(gpu.interpolate_next(a, 2)[0], a)
        cont = gpu.interpolate_next(b, 6)
        np.testing.assert_array_equal(cont, gpu.interpolate_batch(a, b, 6))
        np.testing.assert_array_equal(cont[2], gpu.interpolate_batch(a, b, 2)[0])
        np.testing.assert_array_equal(cont[[1, 3]], gpu.interpolate_batch(a, b, 3))
        np.testing.assert_array_equal(gpu.interpolate_batch(b[:-2], dark[:-2], 3), [b[:-2], dark[:-2]])


def landmarks(folder, root, gpus):
    tag, _, frames = next(clips(root, [3], 1920, "screen"))
    if tag != "gow/68":
        raise ValueError(tag)
    preds = {}
    with (folder / "grid.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow("width point mode level cells min median max right96 left96".split())
        for mode, gpu in gpus.items():
            preds[mode] = gpu.interpolate_batch(frames[0], frames[-1], 3)
            inspect_grid(frames, gpu, mode, writer)
    with (folder / "track.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow("width point mode step ref_dx pred_dx ref_corr pred_corr mae".split())
        track(frames, preds, writer)


def bench(args):
    rng = np.random.default_rng(8002)
    with (args.folder / "timing.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow("case adapter width mode round flow_ms fusion_ms total_ms".split())
        for adapter in args.adapters:
            with devices(args.folder, adapter, args.modes) as gpus:
                guards(gpus)
                for width in (1920, 2560):
                    for tag, _, frames in clips(args.clips, [3], width, "screen"):
                        for r in range(-6, args.rounds):
                            for mode in rng.permutation(list(gpus)).tolist():
                                gpu = gpus[mode]
                                gpu.interpolate_batch(frames[0], frames[-1], 3)
                                t = gpu.timing
                                if min(t.flow_ms, t.fusion_ms) <= 0:
                                    raise RuntimeError("Invalid timestamp")
                                if r >= 0:
                                    writer.writerow([tag, adapter, width, mode, r, t.flow_ms,
                                                     t.fusion_ms, t.flow_ms + t.fusion_ms])
                        f.flush()
                        print(tag, adapter, width, flush=True)
                        if tag == "spider/36":
                            break


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--adapters", type=int, nargs="+", default=[1, 0])
    p.add_argument("--rounds", type=int, default=24)
    p.add_argument("--modes", type=int, nargs="+", default=[3, 13, 23])
    p.add_argument("--timing", action="store_true")
    args = p.parse_args()
    cv2.setNumThreads(2)
    if args.timing:
        bench(args)
    else:
        with devices(args.folder, args.adapters[0], args.modes) as gpus:
            guards(gpus)
            landmarks(args.folder, args.clips, gpus)
            geometry(gpus, args.folder / "geometry.csv", 1920)
