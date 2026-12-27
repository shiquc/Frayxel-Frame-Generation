"""Read the two adjacent pixels on the stock local SDK. No replacement shaders.
Run from the Frayxel repository root. The default paths refer to the v0.8.4
validation build and its V2 readback hosts in the sibling .test-tmp folder.
"""
from pathlib import Path
import argparse
from contextlib import ExitStack
import csv
import ctypes as ct
import os
import sys
from tempfile import TemporaryDirectory

import numpy as np

sys.path.insert(0, str(Path.cwd()))
from experiments.coverage.diagnose import flow_grid
from experiments.native_luma.check import Reader
from frayxel.gpu import D3D11


def memory_rgba(g, a, b, n):
    h, w = a.shape[:2]
    out = np.empty((n - 1, h, w, 4), dtype=np.uint8)
    status = g.lib.fxInterpolate(g.handle, w, h, a.ctypes.data, b.ctypes.data,
                                 n, out.ctypes.data, out.nbytes, ct.byref(g.timing))
    if status:
        raise RuntimeError(g.lib.fxLastError().decode(errors="replace"))
    return out


def emit(log, card, api, profile, n, output, nonzero=""):
    for slot, img in enumerate(output, 1):
        left, right = img[128, 127, :3].astype(int), img[128, 128, :3].astype(int)
        log.writerow([card, api, profile, n, slot, *left, *right,
                      abs(left[2] - right[2]), nonzero])


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--work", type=Path, default=Path("../.test-tmp/frayxel-check084"))
    args.add_argument("--cards", nargs="+", type=int, default=[1, 0])
    args.add_argument("--memory-only", action="store_true", help="Skip the V2 readback hosts")
    options = args.parse_args()
    work = options.work.resolve()
    sdk = work / "sdk/Release"
    host = work / "final-host"
    assert Path("frayxel/midpoint.hlsl").read_bytes() == (sdk / "midpoint.hlsl").read_bytes()
    a = np.full((256, 256, 4), (97, 0, 0, 255), np.uint8)
    b = a.copy()
    b[96:160, 96:128] = [0, 0, 254, 255]
    b[96:160, 128:160] = [0, 0, 255, 255]
    log = csv.writer(sys.stdout, lineterminator="\n")
    log.writerow("card api profile n slot left_r left_g left_b right_r right_g right_b blue_gap nonzero_L0_components".split())
    for card in options.cards:
        os.environ["FRAYXEL_DLL"] = str(sdk / "frayxel_gpu.dll")
        with D3D11(adapter=card) as g:
            assert g.embedded_shaders
            print(card, g.adapter, file=sys.stderr)
            outputs = {n: memory_rgba(g, a, b, n) for n in range(2, 7)}
            for n, v in outputs.items():
                packed = g.interpolate_batch(a[:, :, :3].copy(), b[:, :, :3].copy(), n)
                assert np.array_equal(v[..., :3], packed)
        os.environ["FRAYXEL_DLL"] = str(sdk / "frayxel_flow_probe.dll")
        with D3D11(adapter=card) as g:
            for n, v in outputs.items():
                assert np.array_equal(v, memory_rgba(g, a, b, n))
                nonzero = np.count_nonzero(flow_grid(g, a.shape, 0))
                emit(log, card, "memory_d3d11", "standard", n, v, nonzero)
        if options.memory_only:
            continue
        # These hosts select balanced by checking the executable's path.
        for api, dll in [("d3d11", "frayxel_gpu.dll"), ("d3d12", "frayxel_d3d12.dll"), ("vk", "frayxel_vk.dll")]:
            for method, profile, mode in [("std", "standard", 0), ("candidate", "balanced", 0), ("std", "performance", 3)]:
                assert (host / method / "Release" / dll).read_bytes() == (sdk / dll).read_bytes()
                with TemporaryDirectory() as tmp, ExitStack() as stack:
                    reader = Reader(stack, host, Path(tmp), api, card, method)
                    for n in outputs:
                        v = reader.render(a, b, n, mode)
                        emit(log, card, api, profile, n, v)


if __name__ == "__main__":
    main()
