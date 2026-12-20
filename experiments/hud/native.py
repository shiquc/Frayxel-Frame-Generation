"""Compare two Release builds using native D3D11, D3D12 and Vulkan texture I/O."""
import argparse
import csv
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from experiments.hud.evaluate import scene


def probe(build, api, adapter, work, n):
    exe = build.resolve() / "Release" / f"sdr_{api}.exe"
    output = work / "out.bin"
    output.unlink(missing_ok=True)
    run = subprocess.run([exe, str(adapter), "1920", "1080", "rgba8", str(n),
                          work / "pair.bin", output, "--bench"],
                         capture_output=True, timeout=90)
    if run.returncode:
        raise RuntimeError((exe, run.stderr))
    times = np.fromstring(run.stdout.decode(), sep=" ")
    if len(times) != 40 or not np.all(times > 0):
        raise ValueError("Bad GPU timestamps")
    pixels = np.fromfile(output, np.uint8).reshape(n-1, 1080, 1920, 4)
    return pixels[..., :3], times


def compare(args, work, writer):
    versions = [("base", args.base), ("sdk", args.build)]
    for shift in args.shifts:
        for n in (2, 3, 4):
            frames, areas = scene(7, shift, n)
            with (work / "pair.bin").open("wb") as pair:
                for im in (frames[0], frames[-1]):
                    cv2.cvtColor(im, cv2.COLOR_RGB2RGBA).tofile(pair)
            target = np.stack(frames[1:-1])
            for adapter in args.adapters:
                for api in ("d3d11", "d3d12", "vk"):
                    for name, build in versions:
                        result, times = probe(build, api, adapter, work, n)
                        err = np.abs(result.astype(np.int16)-target).max(axis=-1) > 32
                        counts = []
                        for tag in REGIONS:
                            roi, mask = areas[tag]
                            counts.append(np.count_nonzero(err[(slice(None), *roi)][:, mask]))
                        writer.writerow([adapter, api, shift, n, name,
                                         *np.percentile(times, [50, 95]).round(5), *counts])
                versions.reverse()
            versions.reverse()


REGIONS = ("red", "green", "cyan", "white", "health", "subtitle", "repeat", "fence", "moving")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "build", "csv"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--adapters", nargs="+", type=int, default=[1, 0])
    parser.add_argument("--shifts", nargs="+", type=int, default=[-96, 96])
    args = parser.parse_args()
    with TemporaryDirectory(dir=args.csv.parent) as tmp, args.csv.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["adapter", "api", "shift", "n", "method", "p50", "p95", *REGIONS])
        compare(args, Path(tmp), writer)
