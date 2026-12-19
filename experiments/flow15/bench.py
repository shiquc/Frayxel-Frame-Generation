"""Measure isolated D3D11 GPU time per 3x pair on matched 1080p inputs."""

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.flow15.evaluate import scene
from experiments.side11.bench import rgba, variants


def measure(root, adapter, rounds, candidate, *, extra=(), rapid=False):
    names = ("base", candidate, *extra)
    with (root / f"time-{adapter}-{'-'.join(names[1:])}.csv").open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(("case", "fast", "round", "method", "flow_ms", "fusion_ms"))
        for fast in (False, True):
            with variants(root, adapter, names, fast) as devices:
                print(devices["base"].adapter, "half" if fast else "full", flush=True)
                for kind in ("yaw", "overlay", "pan", "object") + (("rapid",) if rapid else ()):
                    frames = (scene(15001, "yaw", 6, 90, 1920) if kind == "rapid"
                              else scene(15001, kind, 3, 90, 1920))
                    a, b = (cv2.cvtColor(frames[i], cv2.COLOR_RGB2RGBA) for i in (0, -1))
                    dst = np.empty((2, *a.shape), np.uint8)
                    times = {key: [] for key in names}
                    for i in range(-6, rounds):
                        offset = i % len(names)
                        for name in names[offset:] + names[:offset]:
                            flow, fusion = rgba(devices[name], a, b, 3, dst)
                            if i >= 0:
                                if min(flow, fusion) <= 0:
                                    raise RuntimeError("Invalid GPU timestamps")
                                writer.writerow((kind, int(fast), i, name, flow, fusion))
                                times[name].append(flow + fusion)
                    print(kind, {k: round(float(np.median(v)), 4) for k, v in times.items()}, flush=True)
                    out.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--rounds", type=int, default=24)
    parser.add_argument("--candidate", default="reuse")
    parser.add_argument("--extra", nargs="+", default=[])
    parser.add_argument("--rapid", action="store_true")
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("Use a positive round count")
    cv2.setNumThreads(2)
    measure(args.folder, args.adapter, args.rounds, args.candidate, extra=args.extra, rapid=args.rapid)
