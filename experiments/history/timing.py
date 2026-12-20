"""Randomized D3D11 GPU timings. Time only the second pair, including history reads."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.history.evaluate import clips, configure
from experiments.side11.bench import variants


def guards(devices):
    gpu = devices["history"]
    rng = np.random.default_rng(800)
    a = rng.integers(64, 160, (361, 641, 3), dtype=np.uint8)
    b = np.roll(a, 28, axis=1)
    dark = np.zeros_like(a)
    ref = devices["base"].interpolate_batch(a, b, 3)
    for mode in [21, 22, 23, 31, 32, 33]:
        configure(gpu, mode)
        cut = gpu.interpolate_batch(dark, a, 3)
        np.testing.assert_array_equal(cut, [dark, a])
        np.testing.assert_array_equal(gpu.interpolate_next(b, 3), ref)
        np.testing.assert_array_equal(gpu.interpolate_next(dark, 3), [b, dark])
        np.testing.assert_array_equal(gpu.interpolate_batch(a, b, 3), ref)
        try:
            gpu.interpolate_next(b[:-1], 3)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Resized continuation accepted")
        np.testing.assert_array_equal(gpu.interpolate_batch(a[:-1], b[:-1], 3),
                                      devices["base"].interpolate_batch(a[:-1], b[:-1], 3))


def bench(args):
    rng = np.random.default_rng(8001)
    with (args.folder / "timing.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow("case adapter width mode round flow_ms fusion_ms total_ms".split())
        for adapter in args.adapters:
            with variants(args.folder, adapter, ["base", "history"], False) as gpus:
                guards(gpus)
                for width in (1920, 2560):
                    for tag, past, frames in clips(args.clips, [3], width, "screen"):
                        if tag not in ("gow/68", "spider/36"):
                            continue
                        for r in range(-6, args.rounds):
                            for mode in rng.permutation([0, 20, 31, 33]).tolist():
                                gpu = gpus["history" if mode else "base"]
                                if mode:
                                    configure(gpu, mode)
                                gpu.interpolate_batch(past, frames[0], 2)
                                gpu.interpolate_next(frames[-1], 3)
                                t = gpu.timing
                                if min(t.flow_ms, t.fusion_ms) <= 0:
                                    raise RuntimeError("Invalid timestamp")
                                if r >= 0:
                                    writer.writerow([tag, adapter, width, mode, r, t.flow_ms,
                                                     t.fusion_ms, t.flow_ms + t.fusion_ms])
                        print(tag, adapter, width, flush=True)
                        f.flush()
                        if tag == "spider/36":
                            break


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--adapters", type=int, nargs="+", default=[1, 0])
    p.add_argument("--rounds", type=int, default=24)
    cv2.setNumThreads(2)
    bench(p.parse_args())
