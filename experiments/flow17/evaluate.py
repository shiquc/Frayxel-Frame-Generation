"""D3D11 tests for motion failures. Local clips are never copied to the repository."""

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.compare import window
from experiments.coverage.diagnose import flow_grid
from experiments.side11.bench import rgba, variants
from frayxel.batch_sequence import frame_errors, stream
from frayxel.sequences import contours, contour_counts


def clips(root):
    # Starts selected by horizontal template displacement before running the variants.
    sources = [
        ("skyrim", "frayxel-gameplay-ab-20261213/clips/skyrim.mp4", [240, 304, 324, 432]),
        ("gow", "frayxel-v04-motion-20261213/17.mp4", [60, 64, 68, 72]),
        ("spider", "frayxel-v04-independent-20261213/1.mp4", [32, 36, 88, 200]),
    ]
    yield from read_windows(root, sources)


def read_windows(root, sources):
    for tag, path, starts in sources:
        cap = cv2.VideoCapture(str(root / path))
        try:
            if not cap.isOpened():
                raise FileNotFoundError(root / path)
            for start in starts:
                cap.set(cv2.CAP_PROP_POS_FRAMES, start)
                raw = []
                for i in range(5):
                    ok, image = cap.read()
                    if not ok:
                        raise ValueError(f"Missing frame {start+i} of {tag}")
                    raw.append(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
                for width in (1920, 2560):
                    if raw[0].shape[1] < width:
                        continue
                    frames = [cv2.resize(im[:im.shape[1]*9//16], (width, width*9//16),
                                         interpolation=cv2.INTER_AREA) for im in raw]
                    for n in (2, 3, 4):
                        yield f"{tag}/{start}", frames[:n+1]
        finally:
            cap.release()


def regression(root):
    """First complete windows of 15 continuous shots, independent of the measured gain."""
    for folder in sorted(p for p in root.glob("*/*") if p.is_dir()):
        batch = []
        for index, image, _ in stream(folder):
            batch.append(image)
            if len(batch) == 5:
                for n in (2, 3, 4):
                    yield folder.relative_to(root).as_posix(), batch[:n+1]
                break


def pans(width):
    h = width*9//16
    rng = np.random.default_rng(17025)
    img = sum(cv2.resize(rng.integers(0, 80, (h//k, (width+400)//k, 3), dtype=np.uint8),
                         (width+400, h)) for k in (4, 16, 64))
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.int16)
    for gain in (1, 2):
        tex = cv2.cvtColor(np.clip(120+(gray-120)*gain, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2RGB)
        for shift in (96, 192, 336):
            for n in (2, 3, 4):
                yield f"pan{gain}/{shift}", [tex[:, i*shift//n:i*shift//n+width].copy()
                                              for i in range(n+1)]


def configure(gpus):
    for name, gpu in gpus.items():
        if name in ("wide", "relative", "combo", "vote", "strict") and gpu.lib.fxSetWideMotion(gpu.handle, 1):
            raise RuntimeError(gpu.lib.fxLastError())


def position(image, origin):
    # Global translation diagnostic on a central patch. Low correlation is
    # ambiguous (including double images), so retain the peak score too.
    h, w = image.shape[:2]
    y, x = h//2, w//2
    line = image[y-48:y+48, :, 0]
    patch = origin[y-48:y+48, x-100:x+100, 0]
    scores = cv2.matchTemplate(line, patch, cv2.TM_CCOEFF_NORMED)
    _, peak, _, (u, _) = cv2.minMaxLoc(scores)
    return x-100-u, peak


def evaluate(gpus, cases, path):
    with path.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow("case width n method step kind edge pixels sse border extra missing truth_edges "
                        "repeat raw cut pos peak changed".split())
        for case, frames in cases:
            a, b = frames[0], frames[-1]
            h, w = a.shape[:2]
            n = len(frames)-1
            targets = window(frames)
            edges = [contours(im) for im in frames[1:-1]]
            for name, gpu in gpus.items():
                result = gpu.interpolate_batch(a, b, n)
                if name == "base":
                    base = result
                grid = flow_grid(gpu, a.shape, 0)
                cut = int((grid[0, 0] == 16384).all())
                previous = a
                for row in frame_errors(targets, result):
                    i = row[2]
                    frame = result[i-1] if i < n else b
                    counts = (0, 0, 0)
                    border = changed = 0
                    if i < n:
                        counts = contour_counts(frame, edges[i-1])
                        border = round(sum(cv2.norm(frame[:, s], frames[i][:, s], cv2.NORM_L2SQR)
                                           for s in (slice(0, w//8), slice(-w//8, None))))
                        changed = int(not np.array_equal(frame, base[i-1]))
                    shift = position(frame, a) if case.startswith("pan") else ("", "")
                    writer.writerow((case, w, n, name, i, row[3], row[5], row[4], row[8], border, *counts,
                                     int(np.array_equal(frame, previous)), int(np.array_equal(frames[i-1], frames[i])),
                                     cut, *shift, changed))
                    previous = frame
            file.flush()


def timing(gpus, cases, path, rounds):
    names = list(gpus)
    with path.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow("case width n method round flow fusion".split())
        for case, frames in cases:
            if case not in ("skyrim/304", "gow/64", "spider/36"):
                continue
            n = len(frames)-1
            a, b = [cv2.cvtColor(frames[j], cv2.COLOR_RGB2RGBA) for j in (0, -1)]
            buf = np.empty((n-1, *a.shape), np.uint8)
            for i in range(-8, rounds):
                k = i % len(names)
                for name in names[k:] + names[:k]:
                    flow, fusion = rgba(gpus[name], a, b, n, buf)
                    if i >= 0:
                        if min(flow, fusion) <= 0:
                            raise RuntimeError("Invalid GPU timestamps")
                        writer.writerow((case, a.shape[1], n, name, i, flow, fusion))
            file.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--clips", type=Path)
    sources.add_argument("--shots", type=Path)
    parser.add_argument("--rounds", type=int)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--three-only", action="store_true", help="Isolate the dev16 interaction on clips")
    parser.add_argument("--names", nargs="+", default=["base", "wide", "relative", "side"])
    args = parser.parse_args()
    if args.names[0] != "base" or (args.rounds is not None and (not args.clips or args.rounds < 1)):
        parser.error("List base first. Timing requires clips and a positive round count.")
    if args.three_only and not args.clips:
        parser.error("Use --three-only with --clips")
    cv2.setNumThreads(2)
    with variants(args.folder, args.adapter, args.names, False) as devices:
        configure(devices)
        label = "timing" if args.rounds else ("clips" if args.clips else str(args.width))
        if args.shots:
            label = "shots"
        if args.three_only:
            label += "-3x"
        target = args.folder / f"{label}-{args.adapter}-{'-'.join(args.names)}.csv"
        if args.clips:
            cases = clips(args.clips)
            if args.three_only:
                cases = (pair for pair in cases if len(pair[1]) == 4)
            if args.rounds:
                timing(devices, cases, target, args.rounds)
            else:
                evaluate(devices, cases, target)
        elif args.shots:
            evaluate(devices, regression(args.shots), target)
        else:
            evaluate(devices, pans(args.width), target)
