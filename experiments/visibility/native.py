"""Compare native RGBA8 output quality and paired D3D12/Vulkan GPU times."""
import argparse
import csv
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from experiments.coverage.compare import window
from experiments.flow17.evaluate import read_windows
from frayxel.batch_sequence import frame_errors
from frayxel.sequences import contour_counts, contours


def probe(build, api, adapter, shape, n, work, baseline=None):
    h, w = shape
    out = work / "result.rgba"
    out.unlink(missing_ok=True)
    command = [build / "Release" / f"sdr_{api}.exe", str(adapter), str(w), str(h),
               "rgba8", str(n), work / "pair.rgba", out]
    if baseline:
        command.extend(["--bench", baseline / "Release" / f"frayxel_{api}.dll"])
    run = subprocess.run(command, capture_output=True, timeout=90)
    if run.returncode:
        raise RuntimeError((command, run.stderr))
    times = {}
    if baseline:
        # After eight warmups each group is sdk, base, base, sdk.
        t = np.fromstring(run.stdout.decode(), sep=" ").reshape(10, 4)
        if not np.isfinite(t).all() or t.min() <= 0:
            raise ValueError("Invalid GPU timestamps")
        for tag, columns in (("base", [1, 2]), ("sdk", [0, 3])):
            times[tag] = np.percentile(t[:, columns], [50, 95]).round(5)
    return np.fromfile(out, np.uint8).reshape(n-1, h, w, 4)[..., :3].copy(), times


def compare(args, work, writer):
    cases = read_windows(args.clips, [
        ("spider", "frayxel-v04-independent-20261213/1.mp4", [36]),
        ("gow", "frayxel-v04-motion-20261213/17.mp4", [64, 68]),
    ])
    for case, frames in cases:
        h, w = frames[0].shape[:2]
        n = len(frames)-1
        with (work / "pair.rgba").open("wb") as pair:
            for image in (frames[0], frames[-1]):
                cv2.cvtColor(image, cv2.COLOR_RGB2RGBA).tofile(pair)
        targets = window(frames)
        edges = [contours(im) for im in frames[1:-1]]
        for adapter in args.adapters:
            for api in ("d3d11", "d3d12", "vk"):
                ref, _ = probe(args.base, api, adapter, (h, w), n, work)
                # D3D11 uses the existing in-process flow17 timing harness.
                out, times = probe(args.build, api, adapter, (h, w), n, work,
                                   None if api == "d3d11" else args.base)
                if api == "d3d11":
                    reference = {"base": ref, "sdk": out}
                for method, images in (("base", ref), ("sdk", out)):
                    rows = list(frame_errors(targets, images))
                    extra, missing, truth = np.sum([contour_counts(im, edge)
                                                   for im, edge in zip(images, edges)], axis=0)
                    diff = cv2.norm(images.reshape(-1, 3), reference[method].reshape(-1, 3), cv2.NORM_L1)
                    writer.writerow((case, w, n, adapter, api, method, sum(r[8] for r in rows),
                                     extra, missing, truth, sum(r[5] for r in rows), int(diff),
                                     *times.get(method, ("", ""))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "build", "clips", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--adapters", nargs="+", type=int, default=[1, 0])
    args = parser.parse_args()
    cv2.setNumThreads(2)
    with TemporaryDirectory(dir=args.output.parent) as tmp, args.output.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow("case width n adapter api method sse extra missing truth_edges temporal "
                        "l1_vs_d3d11 p50_ms p95_ms".split())
        compare(args, Path(tmp), writer)
