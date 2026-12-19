"""Compare D3D11 RGB outputs on continuous shots and deliberately spliced pairs."""

import argparse
import os
from contextlib import ExitStack
from itertools import permutations
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from experiments.side11.bench import measure
from experiments.side11.evaluate import batches
from frayxel.gpu import D3D11


def verify(args):
    def open_gpu(build, fast):
        lib = build.resolve() / "Release/frayxel_gpu.dll"
        # The Python default would load the current checkout's shader in
        # both DLLs, accidentally switching the baseline to a custom shader.
        shader = None if fast else lib.with_name("midpoint.hlsl")
        with patch.dict(os.environ, FRAYXEL_DLL=str(lib)):
            gpu = stack.enter_context(D3D11(args.adapter, shader=shader, performance=fast, half_flow=fast))
        if not gpu.embedded_shaders:
            raise RuntimeError("Expected the embedded shader bundle")
        return gpu

    with ExitStack() as stack:
        modes = [(open_gpu(args.baseline, fast), open_gpu(args.build, fast)) for fast in (False, True)]
        if any(old.lib._handle == new.lib._handle for old, new in modes):
            raise ValueError("Use two different builds")
        if args.timings:
            args.timings.mkdir(parents=True, exist_ok=True)
            for label, (old, new) in zip(("standard", "performance"), modes):
                target = args.timings / f"scene-{args.adapter}-{label}.csv"
                measure({"base": old, "cut": new}, args.pairs, 32, target, warmup=8)
        count = 0
        for name, batch in batches(args.shots, "sequence"):
            a, b = batch[0][1], batch[-1][1]
            for fast, (old, new) in enumerate(modes):
                reference = old.interpolate_batch(a, b, 4)
                result = new.interpolate_batch(a, b, 4)
                if not np.array_equal(result, reference):
                    raise RuntimeError(f"Output changed in {name}, mode {fast}")
            count += 1
        if not count:
            raise ValueError("No five-frame windows")
        print(f"Unchanged in both modes: {count} batches", flush=True)
        pairs = [np.fromfile(path, np.uint8).reshape(2, 1080, 1920, 4) for path in args.pairs]
        for fast, (_, gpu) in enumerate(modes):
            hits = total = 0
            for i, j in permutations(range(len(pairs)), 2):
                a, b = [np.ascontiguousarray(x[..., :3]) for x in (pairs[i][0], pairs[j][1])]
                result = gpu.interpolate_batch(a, b, 4)
                total += 1
                if np.array_equal(result, [a, a, b]):
                    hits += 1
                else:
                    print("Missed splice", args.pairs[i].stem, args.pairs[j].stem)
            print(f"Half flow {fast}: {hits}/{total} splices", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("build", type=Path)
    parser.add_argument("shots", type=Path)
    parser.add_argument("pairs", type=Path, nargs="+", help="One 1080p RGBA8 pair per distinct scene")
    parser.add_argument("--adapter", type=int, default=-1)
    parser.add_argument("--timings", type=Path, help="Directory for alternating 2x/4x GPU timings")
    args = parser.parse_args()
    if len(args.pairs) < 2:
        parser.error("Supply at least two different scenes")
    cv2.setNumThreads(2)
    verify(args)
