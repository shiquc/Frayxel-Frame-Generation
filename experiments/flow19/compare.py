"""Compare two normal CMake builds with each DLL's own embedded shaders."""
import argparse
from contextlib import ExitStack
from pathlib import Path
import os
from unittest.mock import patch

import cv2

from experiments.flow17.evaluate import clips, evaluate, timing
from experiments.flow18.evaluate import additional
from frayxel.gpu import D3D11


def compare(args):
    dll = "frayxel_gpu.dll" if args.rounds else "frayxel_flow_probe.dll"
    with ExitStack() as stack:
        devices = {}
        for name, root in (("base", args.base), ("dev19", args.build)):
            folder = root.resolve() / "Release"
            with patch.dict(os.environ, FRAYXEL_DLL=str(folder / dll)):
                gpu = stack.enter_context(D3D11(args.adapter, shader=folder / "midpoint.hlsl"))
            if not gpu.embedded_shaders:
                raise RuntimeError(f"Shader mismatch in {folder}")
            devices[name] = gpu
        if devices["base"].lib._handle == devices["dev19"].lib._handle:
            raise ValueError("Choose two independent builds")
        args.out.mkdir(exist_ok=True, parents=True)
        if args.rounds:
            timing(devices, clips(args.clips), args.out / f"timing-{args.adapter}.csv", args.rounds)
        else:
            for label, cases in (("original", clips), ("additional", additional)):
                evaluate(devices, cases(args.clips), args.out / f"{label}-{args.adapter}.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "build", "clips", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--rounds", type=int, default=0)
    args = parser.parse_args()
    if args.rounds < 0:
        parser.error("Use zero for quality checks or a positive round count for timing")
    cv2.setNumThreads(2)
    compare(args)
