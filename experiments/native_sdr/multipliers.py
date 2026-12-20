"""Measure whole GPU batches and compare every phase with held-out video frames."""
import argparse
import csv
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np


def read_clip(path, start):
    cap = cv2.VideoCapture(str(path))
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start)
        frames = []
        for i in range(7):
            ok, image = cap.read()
            if not ok:
                raise ValueError(f"Cannot decode frame {start+i} of {path}")
            frames.append(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        return frames
    finally:
        cap.release()


def measure(build, work, writer, frames, name, adapter, rate):
    h, w = frames[0].shape[:2]
    pair, out = work / "pair.bin", work / "out.bin"
    with pair.open("wb") as f:
        for im in (frames[0], frames[rate]):
            cv2.cvtColor(im, cv2.COLOR_RGB2RGBA).tofile(f)
    for api in ("d3d11", "d3d12", "vk"):
        out.unlink(missing_ok=True)
        command = [build / "Release" / f"sdr_{api}.exe", str(adapter), str(w), str(h),
                   "rgba8", str(rate), pair, out, "--bench"]
        ticks = np.fromstring(subprocess.check_output(command, timeout=90).decode(), sep=" ")
        if ticks.size != 40 or not np.isfinite(ticks).all() or ticks.min() <= 0:
            raise ValueError("Invalid timestamp series")
        batch = np.fromfile(out, np.uint8).reshape(rate-1, h, w, 4)
        if not np.all(batch[..., 3] == 255):
            raise ValueError("Non-opaque output")
        rgb = batch[..., :3].copy()
        if api == "d3d11":
            ref = rgb
        diff = cv2.norm(rgb, ref, cv2.NORM_INF)
        sse = sum(cv2.norm(im, frames[i], cv2.NORM_L2SQR) for i, im in enumerate(rgb, 1))
        db = 10 * np.log10(255**2 * rgb.size / sse) if sse else np.inf
        row = [name, w, adapter, api, rate, *np.percentile(ticks, [50, 95]).round(5),
               round(db, 4), int(diff), np.count_nonzero(rgb != ref)]
        writer.writerow(row)
        print(*row, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("video", type=Path)
    parser.add_argument("start", type=int)
    parser.add_argument("--adapters", type=int, nargs="+", default=[0])
    args = parser.parse_args()
    raw = read_clip(args.video, args.start)
    cv2.setNumThreads(2)
    with TemporaryDirectory(dir=args.output.parent) as tmp, args.output.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow("start width adapter api rate p50_ms p95_ms psnr_db max_vs_11 changed_channels".split())
        for width in (1920, 2560):
            height = width * 9 // 16
            if raw[0].shape[1] < width or raw[0].shape[0] < height:
                raise ValueError("Need a source at least 2560x1440")
            frames = [cv2.resize(im[:im.shape[1]*9//16], (width, height),
                                 interpolation=cv2.INTER_AREA) for im in raw]
            for adapter in args.adapters:
                for rate in (4, 5, 6):
                    measure(args.build, Path(tmp), writer, frames, args.start, adapter, rate)
                    f.flush()


if __name__ == "__main__":
    main()
