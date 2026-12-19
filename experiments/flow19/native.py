"""Check native Release builds on a fast pan and a slower window."""
import argparse
import csv
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from experiments.flow17.evaluate import read_windows


def run(args):
    cases = read_windows(args.clips, [
        ("spider", "frayxel-v04-independent-20261213/1.mp4", [36]),
        ("gow", "frayxel-v04-motion-20261213/17.mp4", [64]),
    ])
    args.out.mkdir(exist_ok=True, parents=True)
    target = "paired-d3d12.csv" if args.paired else "native.csv"
    with TemporaryDirectory(dir=args.out) as tmp, (args.out / target).open("w", newline="") as file:
        src, dst = Path(tmp) / "pair.rgba", Path(tmp) / "result.rgba"
        writer = csv.writer(file)
        if args.paired:
            writer.writerow("case width n adapter base_ms dev19_ms base_p95_ms dev19_p95_ms".split())
        else:
            writer.writerow("case width n adapter api build sse p50_ms p95_ms".split())
        versions = [("base", args.base), ("dev19", args.build)]
        for case, frames in cases:
            h, w = frames[0].shape[:2]
            n = len(frames)-1
            with src.open("wb") as stream:
                for image in (frames[0], frames[-1]):
                    cv2.cvtColor(image, cv2.COLOR_RGB2RGBA).tofile(stream)
            for adapter in args.adapters:
                if args.paired:
                    # The probe discards eight warmups. Each subsequent group
                    # of four is ordered dev19, base, base, dev19.
                    run = subprocess.run([args.build / "Release/sdr_d3d12.exe", str(adapter),
                                          str(w), str(h), "rgba8", str(n), src, dst, "--bench",
                                          args.base / "Release/frayxel_d3d12.dll"],
                                         capture_output=True, timeout=90, check=True)
                    times = np.fromstring(run.stdout.decode(), sep=" ").reshape(10, 4)
                    if not np.all(times > 0):
                        raise ValueError("Invalid GPU timestamps")
                    samples = np.stack([times[:, [1, 2]], times[:, [0, 3]]])
                    stats = np.percentile(samples, [50, 95], axis=(1, 2))
                    writer.writerow((case, w, n, adapter, *stats.round(5).ravel()))
                    file.flush()
                    continue
                for api in ("d3d12", "vk"):
                    for name, build in versions:
                        exe = build / "Release" / f"sdr_{api}.exe"
                        result = subprocess.run([exe, str(adapter), str(w), str(h), "rgba8",
                                                 str(n), src, dst, "--bench"],
                                                capture_output=True, timeout=90)
                        if result.returncode:
                            raise RuntimeError((exe, result.stderr))
                        times = np.fromstring(result.stdout.decode(), sep=" ")
                        if len(times) != 40 or not np.all(times > 0):
                            raise ValueError("Invalid GPU timestamp series")
                        out = np.fromfile(dst, np.uint8).reshape(n-1, h, w, 4)
                        sse = sum(round(cv2.norm(image[..., :3], target, cv2.NORM_L2SQR))
                                  for image, target in zip(out, frames[1:-1]))
                        writer.writerow((case, w, n, adapter, api, name, sse,
                                         *np.percentile(times, [50, 95]).round(5)))
                        file.flush()
                versions.reverse()
            versions.reverse()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "build", "clips", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--adapters", nargs="+", type=int, default=[1, 0])
    parser.add_argument("--paired", action="store_true", help="Interleave both D3D12 builds in one process")
    cv2.setNumThreads(2)
    run(parser.parse_args())
