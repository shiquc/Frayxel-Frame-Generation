"""Verify native SDR probes on one adapter. Run from repository root."""
import argparse
import csv
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from frayxel.data import read_rgb
from frayxel.model import GPU_MODEL, SHAPES, load_model


def pack(colors, fmt):
    alpha = np.ones_like(colors[..., :1])
    if fmt == "rgb10":
        r, g, b = np.moveaxis(np.rint(colors * 1023).astype("<u4"), -1, 0)
        return (r | g << 10 | b << 20 | np.uint32(3 << 30)).tobytes()
    if fmt == "bgra8":
        colors = colors[..., ::-1]
    rgba = np.concatenate([colors, alpha], axis=-1)
    if fmt == "half":
        return rgba.astype("<f2").tobytes()
    if fmt == "rgba16":
        return np.rint(rgba * 65535).astype("<u2").tobytes()
    return np.rint(rgba * 255).astype("u1").tobytes()


def decode(data, fmt, shape):
    if fmt == "rgb10":
        pixels = np.frombuffer(data, "<u4").reshape(shape)
        if not np.all(pixels >> 30 == 3):
            raise ValueError("Wrong alpha")
        return np.stack([(pixels >> s) & 1023 for s in (0, 10, 20)], axis=-1).astype(np.float32) / 1023
    dtype, scale = {"rgba16": ("<u2", 65535), "half": ("<f2", 1)}.get(fmt, ("u1", 255))
    rgba = np.frombuffer(data, dtype).reshape(*shape, 4)
    if not np.all(rgba[..., 3] == scale) or not np.isfinite(rgba).all():
        raise ValueError("Invalid output")
    return rgba[..., :3].astype(np.float32) / scale


def cases(paths):
    x = np.arange(1024, dtype=np.float32)
    ramp = np.tile(np.stack([x, 1023-x, (x*17) % 1024], axis=-1)/1023, (64, 1, 1))
    for fmt in ("rgb10", "rgba8", "bgra8", "half", "rgba16"):
        yield "ramp", fmt, "4", ramp, ramp
    yield "ramp", "rgb10", "model", ramp, ramp
    y, x = np.indices((259, 513))
    a = np.stack([(x*3+y*7)%1024, (x*17+y*2)%1024, (x^y)%1024], axis=-1).astype(np.float32)/1023
    b = np.roll(a, (3, 12), axis=(0, 1))
    for fmt in ("rgba8", "bgra8", "half", "rgba16", "rgb10"):
        yield "shift", fmt, "4", a, b
    for mode in ("2", "3", "model"):
        yield "shift", "rgb10", mode, a, b
    if paths:
        a, b = [read_rgb(Path(file)).astype(np.float32)/255 for file in paths]
        for mode in ("4", "model"):
            yield "game", "rgb10", mode, a, b


def verify(args, work, writer):
    build = args.build.resolve()
    model = load_model(GPU_MODEL)
    np.concatenate([model[k].ravel() for k in SHAPES]).astype("<f4").tofile(work / "weights.bin")
    for case, fmt, mode, a, b in cases(args.game):
        if a.shape != b.shape:
            raise ValueError("Input dimensions differ")
        h, w = a.shape[:2]
        data = pack(a, fmt) + pack(b, fmt)
        (work / "pair.bin").write_bytes(data)
        count = 1 if mode == "model" else int(mode)-1
        for api in ("d3d11", "d3d12", "vk"):
            idx = args.vk_adapter if api == "vk" and args.vk_adapter is not None else args.adapter
            cmd = [build / "Release" / f"sdr_{api}.exe", str(idx), str(w), str(h),
                   fmt, mode, "pair.bin", f"{api}.bin"]
            run = subprocess.run(cmd, cwd=work, stderr=subprocess.PIPE, timeout=90, check=False)
            name = run.stderr.decode(errors="replace").strip()
            if run.returncode:
                raise RuntimeError(f"{case} {fmt} {mode} {api} failed {run.returncode} {name}")
            raw = (work / f"{api}.bin").read_bytes()
            if args.rebind and api != "d3d11":
                (work / f"{api}.bin").unlink()
                rebound = subprocess.run(cmd + ["--rebind"], cwd=work, capture_output=True, timeout=90)
                if rebound.returncode or (work / f"{api}.bin").read_bytes() != raw:
                    raise RuntimeError(f"{case} {fmt} {mode} {api} rebind mismatch {rebound.stderr!r}")
            if args.timings and case == "game":
                timed = subprocess.run(cmd + ["--bench"], cwd=work, capture_output=True, timeout=90)
                if timed.returncode or (work / f"{api}.bin").read_bytes() != raw:
                    raise RuntimeError(f"Repeated {api} dispatch failed or changed output {timed.stderr!r}")
                ms = np.fromstring(timed.stdout.decode(), sep=" ")
                if len(ms) != 40 or not np.all(ms > 0):
                    raise RuntimeError(f"Invalid timestamps {ms}")
                print("ms", mode, api, np.percentile(ms, [50, 95]), flush=True)
                with args.timings.open("a", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerows((api, idx, name, mode, i, t) for i, t in enumerate(ms))
            actual = decode(raw, fmt, (count, h, w))
            if case == "ramp":
                expected = pack(a, "rgba8" if fmt == "bgra8" else fmt)
                if raw != expected * count:
                    raise ValueError(f"{fmt} static ramp changed in {api} {mode}")
            if api == "d3d11":
                reference = actual
            error = np.abs(actual-reference)*1023
            if fmt == "rgb10":
                error = np.rint(error)
            print(case, fmt, mode, api, name, "MAE/max", error.mean(), error.max(), flush=True)
            writer.writerow([case, fmt, mode, w, h, api, idx, name, count, float(error.mean()),
                             float(np.percentile(error, 99.9)), float(error.max()), int(np.count_nonzero(error)),
                             int(np.count_nonzero(error.max(axis=-1) > 8))])
            if case == "shift" and (np.all(actual == actual[0]) and count > 1 or np.all(actual == 0)):
                raise ValueError("Missing motion")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("adapter", type=int)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--vk-adapter", type=int)
    parser.add_argument("--game", nargs=2)
    parser.add_argument("--rebind", action="store_true", help="Check full outputs after changing inputs and outputs")
    parser.add_argument("--timings", type=Path, help="Compare repeated game outputs and write timestamp samples")
    args = parser.parse_args()
    if args.timings:
        if not args.game or args.timings.resolve() == args.csv.resolve():
            parser.error("--timings requires --game and a separate CSV")
        args.timings.write_text("api,adapter,device,mode,index,gpu_ms\n", encoding="utf-8")
    with TemporaryDirectory() as tmp, args.csv.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("case format mode width height api adapter device frames mae10 p999_10 max10 "
                         "differing_channels pixels_over_8").split())
        verify(args, Path(tmp), writer)
