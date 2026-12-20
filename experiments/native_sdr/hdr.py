"""Run native HDR pixel checks and optional GPU timestamp measurements."""
import argparse
import csv
import subprocess
import tempfile
from pathlib import Path

import numpy as np


def pack(rgb, mode):
    if mode in ("scrgb", "half"):
        return np.concatenate((rgb, np.ones_like(rgb[..., :1])), axis=-1).astype("<f2")
    r, g, b = np.moveaxis(np.rint(1023 * rgb).astype("<u4"), -1, 0)
    return (r | (g << 10) | (b << 20) | (3 << 30))[..., None]


def texture(w, h):
    y, x = np.indices((h, w), dtype=np.int32)
    return np.stack([(x*3 + y*5 + 97*k + 39*((x//13) ^ (y//9))) % 1024
                     for k in range(3)], axis=-1).astype(np.float32) / 1023


def probe(build, folder, backend, adapter, mode, n, a, b, timed=False):
    h, w, c = a.shape
    src, dst = folder / "in.bin", folder / "out.bin"
    with src.open("wb") as f:
        a.tofile(f)
        b.tofile(f)
    dst.unlink(missing_ok=True)
    cmd = [build / "Release" / f"sdr_{backend}.exe", str(adapter), str(w), str(h),
           mode, str(n), src, dst]
    p = subprocess.run(cmd + (["--bench"] if timed else []), capture_output=True)
    if p.returncode:
        raise RuntimeError((cmd, p.returncode, p.stderr))
    if timed:
        times = np.fromstring(p.stdout.decode("ascii"), sep=" ")
        assert times.size == 40 and np.all(times > 0), times
        return times
    return np.fromfile(dst, a.dtype).reshape(n-1, h, w, c)


def check(args, folder, backend, adapter):
    for mode, sdr in (("scrgb", "half"), ("hdr10", "rgb10")):
        def run(a, b, n=6):
            return probe(args.build, folder, backend, adapter, mode, n,
                         pack(a, mode), pack(b, mode))

        # Include every PQ code in each channel and signed, extended FP16.
        x = np.arange(1024)
        ramp = np.stack([x, 1023-x, (x*17) % 1024], axis=-1) / 1023
        if mode == "scrgb":
            ramp = ramp * [2, 125, 12.5] - [0.5, 0, 0]
        ramp = np.tile(ramp, (65, 1, 1))
        assert np.all(run(ramp, ramp) == pack(ramp, mode)), (backend, mode, "still")
        black = np.zeros((73, 129, 3))
        white = black + (12.5 if mode == "scrgb" else 1)
        cut = run(black, white)
        assert np.all(cut[:3] == pack(black, mode)) and np.all(cut[3:] == pack(white, mode))
        a, b, mid = (4, 8, 6) if mode == "scrgb" else (512/1023, 592/1023, 559/1023)
        assert np.all(run(black+a, black+b, 2) == pack(black+mid, mode)), (backend, mode, "mid")
        if mode == "hdr10":
            # Independent ST 2084 midpoints in dark, midtone and highlight channels.
            low = np.array([32, 512, 904])
            expected = np.array([88, 559, 951])
            color = run(black + low/1023, black + (low+80)/1023, 2)
            assert np.all(color == pack(black + expected/1023, mode)), (backend, "PQ RGB")
        rgb = texture(257, 143)
        shift = np.roll(rgb, 12, axis=1)
        if args.baseline:
            data = pack(rgb, sdr), pack(shift, sdr)
            old, new = [probe(build, folder, backend, adapter, sdr, 6, *data)
                        for build in (args.baseline, args.build)]
            assert old.tobytes() == new.tobytes(), (backend, sdr, "regression")
        if mode == "scrgb":
            rgb, shift = rgb*13 - 0.5, shift*13 - 0.5
        for n in range(2, 7):
            result = run(rgb, shift, n)
            for frame in result:
                if mode == "scrgb":
                    assert np.isfinite(frame).all() and frame.min() < 0 and frame.max() > 10
                    assert np.all(frame[..., 3] == 1)
                else:
                    assert np.all((frame >> 30) == 3)
                assert np.any(frame != pack(rgb, mode)) and np.any(frame != pack(shift, mode))
        print("PASS", adapter, backend, mode, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--adapters", type=int, nargs="+", default=[0])
    parser.add_argument("--bench", type=Path, help="write GPU timings to this CSV")
    args = parser.parse_args()
    backends = ("d3d11", "d3d12", "vk")
    with tempfile.TemporaryDirectory(dir=args.scratch) as tmp:
        folder = Path(tmp)
        for adapter in args.adapters:
            for backend in backends:
                check(args, folder, backend, adapter)
        if args.bench:
            with args.bench.open("w", newline="", encoding="utf8") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(["adapter", "backend", "width", "height", "mode", "multiplier",
                                 "samples", "median_ms", "p95_ms"])
                for w, h in ((1920, 1080), (2560, 1440)):
                    rgb = texture(w, h)
                    for adapter in args.adapters:
                        for backend in backends:
                            for mode in ("half", "scrgb", "rgb10", "hdr10"):
                                a = pack(rgb, mode)
                                b = np.roll(a, 12, axis=1)
                                for n in (3, 6):
                                    times = probe(args.build, folder, backend, adapter, mode, n, a, b, True)
                                    row = [adapter, backend, w, h, mode, n, len(times),
                                           *np.percentile(times, [50, 95]).round(4)]
                                    writer.writerow(row)
                                    print(*row, flush=True)


if __name__ == "__main__":
    main()
