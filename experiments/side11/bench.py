"""Alternate performance-mode D3D11 variants on fixed RGBA pairs."""

import argparse
import csv
import ctypes as ct
import os
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

import numpy as np

from frayxel.gpu import D3D11


@contextmanager
def variants(root, adapter, names, fast=True):
    with ExitStack() as stack:
        gpus = {}
        for name in names:
            with patch.dict(os.environ, FRAYXEL_DLL=str(root / f"{name}.dll")):
                # An older DLL must see its own source to select the embedded shaders.
                source = root / f"{name}.hlsl"
                shader = None if fast or (name == "base" and not source.exists()) else source
                gpu = stack.enter_context(D3D11(adapter, performance=fast, half_flow=fast, shader=shader))
            if not gpu.embedded_shaders:
                raise RuntimeError(f"{name} is missing the embedded shader bundle")
            gpus[name] = gpu
        if len({g.lib._handle for g in gpus.values()}) != len(names):
            raise RuntimeError("Each test needs its own DLL")
        yield gpus


def rgba(gpu, a, b, n, output):
    h, w = a.shape[:2]
    if not (a.shape == b.shape == (h, w, 4) and output.shape == (n-1, h, w, 4)
            and all(x.dtype == np.uint8 and x.flags.c_contiguous for x in (a, b, output))):
        raise ValueError("Expected contiguous RGBA8 images and matching output buffer")
    if gpu.lib.fxInterpolate(gpu.handle, w, h, a.ctypes.data, b.ctypes.data, n,
                             output.ctypes.data, output.nbytes, ct.byref(gpu.timing)):
        raise RuntimeError(gpu.lib.fxLastError())
    return gpu.timing.flow_ms, gpu.timing.fusion_ms


def measure(gpus, pairs, rounds, target, warmup=6):
    names = list(gpus)
    with target.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(("case", "multiplier", "round", "method", "flow_ms", "fusion_ms"))
        for path in pairs:
            a, b = np.fromfile(path, np.uint8).reshape(2, 1080, 1920, 4)
            for n in (2, 4):
                output = np.empty((n-1, *a.shape), np.uint8)
                times = {key: [] for key in names}
                for i in range(-warmup, rounds):
                    for j in range(len(names)):
                        name = names[(i+j) % len(names)]
                        flow, fusion = rgba(gpus[name], a, b, n, output)
                        if i >= 0:
                            if min(flow, fusion) <= 0:
                                raise RuntimeError("Invalid GPU timestamps")
                            writer.writerow((path.stem, n, i, name, flow, fusion))
                            times[name].append(flow+fusion)
                print(path.stem, n, {key: round(float(np.median(t)), 4) for key, t in times.items()},
                      flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("pairs", type=Path, nargs="+")
    parser.add_argument("--names", nargs="+", default=["base", "rule", "ml"])
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--rounds", type=int, default=24)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("Use a positive round count")
    with variants(args.folder, args.adapter, args.names) as gpus:
        print(next(iter(gpus.values())).adapter, flush=True)
        label = "-".join(args.names)
        measure(gpus, args.pairs, args.rounds, args.folder / f"time-{args.adapter}-{label}.csv")
