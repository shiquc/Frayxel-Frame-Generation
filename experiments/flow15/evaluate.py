"""3x yaw, translation and continuous-shot diagnostics for D3D11."""

import argparse
import csv
from contextlib import ExitStack
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.compare import window
from experiments.side11.bench import variants
from frayxel.batch_sequence import stream, frame_errors


def project(x, y, focal, angle):
    """Rectilinear camera rotating about its vertical axis, centered coordinates."""
    t = np.tan(angle)
    scale = 1 / (1 - x * (t / focal))
    return (x + focal * t) * scale, y * (scale / np.cos(angle))


def scene(seed, kind, degrees, fov, width=960, angles=None):
    """Render each instant from the same overscanned texture, never from a prediction."""
    w, h = width, width * 9 // 16
    rng = np.random.default_rng(seed)
    texture = sum(cv2.resize(rng.integers(0, v, (2*h//k, 2*w//k, 3), dtype=np.uint8),
                             (2*w, 2*h)) for k, v in ((3, 58), (11, 95), (48, 98)))
    for x in range(0, 2*w, w//12):
        cv2.line(texture, (x, 0), (x, 2*h), (35, 38, 44), max(2, w//240))
    y, x = np.indices((h, w), dtype=np.float32)
    x -= (w-1)/2
    y -= (h-1)/2
    focal = w / (2*np.tan(np.radians(fov/2)))
    frames = []
    for i in range(4):
        t = i / 3 - 0.5
        angle = np.radians(degrees) * t if angles is None else angles[i]
        if kind in ("yaw", "overlay"):
            u, v = project(x, y, focal, angle)
        elif kind == "pan":
            u, v = x + angle*focal, y
        else:
            u, v = x, y
        image = cv2.remap(texture, (u+w-0.5).astype('f'), (v+h-0.5).astype('f'), cv2.INTER_LINEAR)
        if kind in ("overlay", "object"):
            # Rigid textured foreground with narrow protrusions, plus a fixed crosshair.
            left = int(w*(0.46 + 0.07*t))
            top = h*3//5
            patch = texture[:h-top, :w//5]
            for j in range(4):
                lo = w//30*j
                hi = lo + w//55
                image[top:, left+lo:left+hi] = patch[:, lo:hi]
            image[top+h//9:, left:left+w//5] = patch[h//9:]
            cv2.drawMarker(image, (w//2, h//2), (255, 255, 255), cv2.MARKER_CROSS, 17, 3)
        frames.append(image)
    return frames


def sweep(width, *, period=72, seed=15010, fov=90):
    """One continuous left/right cycle with both reversals inside frame pairs."""
    if period < 12 or period % 12:
        raise ValueError("Use a positive multiple of 12 frames")
    phase = (np.arange(period+1) - 1.5) * (2*np.pi / period)
    angles = np.radians(12) * np.sin(phase)
    for i in range(0, period, 3):
        segment = angles[i:i+4]
        frames = scene(seed, "yaw", 0, fov, width, segment)
        sign = np.sign(np.diff(segment))
        label = "reversal" if sign.min() != sign.max() else ("right" if sign[0] > 0 else "left")
        yield f"{label}/{i//3}", window(frames)


def rapid_sweep(width):
    for seed, fov in enumerate((85, 95), 16120):
        for label, batch in sweep(width, period=36, seed=seed, fov=fov):
            yield f"{label}/{fov}", batch


def synthetic(width):
    for seed in range(3):
        for angle in (1, 3, 6, -4):
            fov = (75, 90, 105)[seed]
            for kind in ("yaw", "pan", "overlay", "object"):
                if kind == "object" and angle != 1:
                    continue
                frames = scene(15000+seed, kind, angle, fov, width)
                yield f"{kind}/{fov}/{angle}", window(frames)


def shots(root):
    for folder in sorted(p for p in root.glob("*/*") if p.is_dir()):
        batch = []
        for item in stream(folder):
            batch.append(item)
            if len(batch) == 4:
                yield f"{folder.relative_to(root).as_posix()}/{batch[0][0]}", batch
                batch = [item]


def evaluate(devices, cases, output):
    with output.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("case", "fast", "method", "sse", "edge", "pixels", "inner", "inner_pixels",
                         "center", "sides", "foreground", "changed", "hold"))
        for name, batch in cases:
            a, b = batch[0][1], batch[-1][1]
            h, w = a.shape[:2]
            target = np.stack([item[1] for item in batch[1:3]])
            for fast, gpus in enumerate(devices):
                for method, gpu in gpus.items():
                    result = gpu.interpolate_batch(a, b, 3)
                    if method == "base":
                        reference = result
                    errors = list(frame_errors(batch, result))
                    diff = cv2.absdiff(result.reshape(-1, w, 3), target.reshape(-1, w, 3)).reshape(result.shape)
                    def region(y0, y1, x0, x1):
                        return sum(round(cv2.norm(frame[y0:y1, x0:x1], cv2.NORM_L2SQR)) for frame in diff)
                    center = region(h//8, 7*h//8, 3*w//8, 5*w//8)
                    sides = sum(region(h//8, 7*h//8, k*w//8, (k+1)*w//8) for k in (1, 6))
                    fg = region(3*h//5, h, 2*w//5, 7*w//10)
                    hold = np.array_equal(result[0], a) and np.array_equal(result[1], b)
                    writer.writerow((name, fast, method, sum(r[8] for r in errors),
                                     sum(r[5] for r in errors), sum(r[4] for r in errors),
                                     errors[1][5], errors[1][4], center, sides, fg,
                                     np.count_nonzero(result != reference), int(hold)))
            f.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--width", type=int, default=960)
    cases = parser.add_mutually_exclusive_group()
    cases.add_argument("--shots", type=Path)
    cases.add_argument("--sweep", action="store_true")
    cases.add_argument("--rapid-sweep", action="store_true")
    parser.add_argument("--names", nargs="+", default=["base", "reuse"])
    args = parser.parse_args()
    if args.names[0] != "base":
        parser.error("List base first")
    if args.width < 64:
        parser.error("Use a width of at least 64 pixels")
    cv2.setNumThreads(2)
    label = "shots" if args.shots else ("sweep-" if args.sweep else "") + str(args.width)
    if args.rapid_sweep:
        label = f"rapid-{args.width}"
    output = args.folder / f"{label}-{args.adapter}-{'-'.join(args.names)}.csv"
    with ExitStack() as stack:
        modes = [stack.enter_context(variants(args.folder, args.adapter, args.names, fast)) for fast in (False, True)]
        batches = shots(args.shots) if args.shots else (sweep if args.sweep else synthetic)(args.width)
        if args.rapid_sweep:
            batches = rapid_sweep(args.width)
        evaluate(modes, batches, output)
