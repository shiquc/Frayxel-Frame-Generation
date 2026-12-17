"""Offline CUDA vs D3D11 performance-mode experiment. Never selected by the player."""

import argparse
import csv
import ctypes as ct
import io
import os
from pathlib import Path

import cv2
import numpy as np

from frayxel.benchmark import load_pairs, schedule
from frayxel.core import validate
from frayxel.data import synthetic
from frayxel.gpu import D3D11, Timing, load_library
from frayxel.model import GPU_MODEL, SHAPES, atomic_write, load_model
from frayxel.sequences import compare


class Experiment:
    def __init__(self, adapter, model):
        self.weights = np.concatenate([model[k].ravel() for k in SHAPES]).astype(np.float32)
        lib = self.lib = load_library()
        ptr = ct.c_void_p
        lib.create37.argtypes = [ct.c_int]
        lib.create37.restype = ptr
        lib.destroy37.argtypes = [ptr]
        lib.destroy37.restype = None
        lib.run37.argtypes = [ptr, ct.c_int, ct.c_int, ptr, ptr, ptr, ptr, ptr]
        lib.run37.restype = ct.c_int
        self.handle = lib.create37(adapter)
        if not self.handle:
            raise RuntimeError(lib.fxLastError().decode(errors="replace"))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.lib.destroy37(self.handle)
        self.handle = None

    def _run(self, a, b, output, pure):
        # Inputs and output are contiguous RGBA8 buffers from load_pairs or cvtColor.
        times = (ct.c_double * 4)()
        if self.lib.run37(self.handle, a.shape[1], a.shape[0], a.ctypes.data, b.ctypes.data,
                          None if pure else self.weights.ctypes.data, output.ctypes.data, times):
            raise RuntimeError(self.lib.fxLastError().decode(errors="replace"))
        luma, search, fusion, total = times
        return luma + search, fusion, luma + search + fusion, total

    def interpolate(self, a, b, _model=None, *, flow_only=False):
        validate(a, b)
        left, right = (cv2.cvtColor(x, cv2.COLOR_RGB2RGBA) for x in (a, b))
        out = np.empty_like(left)
        self._run(left, right, out, flow_only)
        return cv2.cvtColor(out, cv2.COLOR_RGBA2RGB)


def check(cuda, d3d, model):
    for i, (w, h) in enumerate([(256, 144), (513, 289), (960, 540), (1920, 1080), (32, 32), (401, 41)]):
        a, y, b = [cv2.resize(x, (w, h), interpolation=cv2.INTER_NEAREST) for x in synthetic(360 + i)]
        for pure in (False, True):
            result = cuda.interpolate(a, b, flow_only=pure)
            ref = d3d.interpolate(a, b, model, flow_only=pure)
            swapped = cuda.interpolate(b, a, flow_only=pure)
            still = cuda.interpolate(y, y, flow_only=pure)
            if not np.array_equal(still, y) or np.abs(result.astype(np.int16) - swapped).max() > 1:
                raise RuntimeError(f"Static or symmetry regression at {w}x{h}, flow_only={pure}")
            err = np.abs(result.astype(np.int16) - ref)
            print(f"{w}x{h} flow_only={pure} HLSL difference mean={err.mean():.5f} max={err.max()}")


def benchmark(pairs, cuda, d3d, output):
    buffer = np.empty_like(pairs[0][1])
    rows = io.StringIO()
    writer = csv.writer(rows)
    writer.writerow(["round", "mode", "pair", "backend", "flow_ms", "fusion_ms", "compute_ms", "total_ms"])

    def call(index, backend, pure):
        _, a, b = pairs[index]
        if backend:
            return cuda._run(a, b, buffer, pure)
        t = Timing()
        if d3d.lib.fxMidpoint(d3d.handle, 1920, 1080, a.ctypes.data, b.ctypes.data,
                              None if pure else cuda.weights.ctypes.data, buffer.ctypes.data, ct.byref(t)):
            raise RuntimeError(d3d.lib.fxLastError().decode(errors="replace"))
        total = t.flow_ms + t.fusion_ms
        return t.flow_ms, t.fusion_ms, total, total

    names = ("hlsl", "cuda")
    for reverse in (False, True):
        for pure in (reverse, not reverse):
            mode = "flow" if pure else "ai"
            for i in range(56):
                for backend in (0, 1):
                    call(i % len(pairs), backend, pure)
            samples = [[], []]
            for index, order in schedule(len(pairs), reverse):
                for backend in order:
                    times = call(index, backend, pure)
                    if not np.isfinite(times).all() or min(times) <= 0:
                        raise RuntimeError("Invalid timestamps")
                    samples[backend].append(times)
                    writer.writerow([1 + reverse, mode, pairs[index][0], names[backend], *times])
            print(f"Round {1 + reverse} {mode} P50/P95 ms: flow, fusion, compute, total including interop")
            for name, values in zip(names, samples):
                print(name, np.percentile(values, [50, 95], axis=0).round(4), flush=True)
    atomic_write(output, rows.getvalue().encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--pairs", type=Path, help="1080p benchmark input")
    parser.add_argument("--quality", type=Path, help="Triplets for sequence metrics")
    parser.add_argument("--limit", type=int, default=48)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    if args.pairs and args.quality:
        parser.error("Choose either --pairs or --quality")
    if args.pairs or args.quality:
        if not args.csv or args.csv.suffix.lower() != ".csv":
            parser.error("Provide --csv output.csv")
    os.environ["FRAYXEL_DLL"] = str((args.build / "cuda37.dll").resolve())
    model = load_model(GPU_MODEL)
    pairs = load_pairs(args.pairs, args.limit) if args.pairs else None
    with Experiment(args.adapter, model) as cuda, D3D11(args.adapter, performance=True) as d3d:
        print(d3d.adapter, flush=True)
        if pairs:
            benchmark(pairs, cuda, d3d, args.csv)
        elif args.quality:
            compare(args.quality, {"cuda": (cuda.interpolate, model), "hlsl": (d3d.interpolate, model)}, args.csv)
        else:
            check(cuda, d3d, model)


if __name__ == "__main__":
    main()
