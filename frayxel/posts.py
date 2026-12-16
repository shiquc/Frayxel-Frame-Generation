"""Check bidirectional flow against visible, individually identified fence posts."""

import argparse
import csv
import io
import tempfile
from pathlib import Path

import numpy as np

from .gpu import D3D11
from .model import atomic_write
from .road import render


def correspondences(source, target):
    """Map post interiors through the projected rectangles, excluding hidden targets."""
    _, labels, boxes = source
    _, other, dest = target
    y, x = np.nonzero(labels)
    ids = labels[y, x]
    # Label zero and objects absent from the destination have no correspondence.
    table = np.zeros((256, 4), np.float64)
    for key in boxes.keys() & dest.keys():
        a, b = np.array(boxes[key]), np.array(dest[key])
        size = a[2:] - a[:2]
        if np.min(size) <= 0 or np.min(b[2:] - b[:2]) <= 0:
            continue
        scale = (b[2:] - b[:2]) / size
        # Convert pixel centres to 2x raster coordinates and back.
        table[key, :2] = scale
        table[key, 2:] = ((.5 - a[:2]) * scale + b[:2] - .5) / 2
    xy = np.column_stack((x, y))
    transform = table[ids]
    expected = xy * transform[:, :2] + transform[:, 2:]
    inside = transform[:, 0] > 0
    inside &= lookup(other, expected) == ids
    return xy[inside], expected[inside], ids[inside]


def lookup(labels, points):
    x, y = np.rint(points).astype(np.int64).T
    inside = (x >= 0) & (x < labels.shape[1]) & (y >= 0) & (y < labels.shape[0])
    result = np.zeros(len(x), labels.dtype)
    result[inside] = labels[y[inside], x[inside]]
    return result


def classify(ids, found):
    """Return disjoint counts for correct, adjacent, other post, and background."""
    diff = np.abs(found.astype(np.int16) - ids)
    same = np.count_nonzero(diff == 0)
    adjacent = np.count_nonzero((found != 0) & (diff == 2))
    background = np.count_nonzero(found == 0)
    return same, adjacent, len(ids) - same - adjacent - background, background


def measure(gpu, a, b, reverse):
    source, target = (b, a) if reverse else (a, b)
    xy, expected, ids = correspondences(source, target)
    idx = xy[:, 1] * a[1].shape[1] + xy[:, 0]
    flow = np.empty_like(expected)
    start = 2 if reverse else 0
    for i in range(0, len(idx), 65536):
        features, _ = gpu.samples(a[0], b[0], idx[i:i + 65536])
        flow[i:i + 65536] = features[:, 0, start:start + 2]
    found = lookup(target[1], xy + flow)
    motion = np.linalg.norm(expected - xy, axis=1)
    error = np.linalg.norm(xy + flow - expected, axis=1)
    for band, select in (("slow", motion < 24), ("fast", motion >= 24)):
        yield band, np.array([*classify(ids[select], found[select]), error[select].sum()])


def alternate_posts(frame):
    """Control for repetition by brightening every other post without moving it."""
    rgb, ids, boxes = frame
    selected = ids % 4 == 2
    control = rgb.copy()
    control[selected] = np.minimum(rgb[selected].astype(np.int16) + 110, 255)
    return control, ids, boxes


def run(output, seed=927, width=1280, count=16, shader=None, *, alternate=False):
    output = Path(output)
    if output.suffix.lower() != ".csv" or not 1 <= count <= 32:
        raise ValueError("Choose a CSV file and 1 to 32 midpoint groups")
    source = Path(shader) if shader else Path(__file__).with_name("midpoint.hlsl")
    code = source.read_text(encoding="utf-8-sig")
    if "#ifdef FX_PROBE_FLOW" not in code:
        raise ValueError("Shader does not support flow diagnostics")
    output.parent.mkdir(parents=True, exist_ok=True)
    report = io.StringIO()
    writer = csv.writer(report, lineterminator="\n")
    writer.writerow(["pattern", "input_hz", "band", "pixels", "same", "adjacent", "other",
                     "background", "mean_epe_px"])
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        probe = Path(tmp) / "probe.hlsl"
        probe.write_text("#define FX_PROBE_FLOW 1\n" + code, encoding="utf8")
        with D3D11(shader=probe) as gpu:
            print(gpu.adapter)
            for hz in (30, 60, 120):
                totals = {band: np.zeros(5) for band in ("slow", "fast")}
                for mid in range(1, count * 2, 2):
                    a, b = (render("fence", mid + sign * 30 / hz, seed, width, track_posts=True)
                            for sign in (-1, 1))
                    if alternate:
                        a, b = alternate_posts(a), alternate_posts(b)
                    for reverse in (False, True):
                        for band, row in measure(gpu, a, b, reverse):
                            totals[band] += row
                for band, row in totals.items():
                    n = int(row[:4].sum())
                    writer.writerow(["alternating" if alternate else "uniform", hz, band,
                                     n, *map(int, row[:4]), f"{row[4]/n:.5f}" if n else ""])
    atomic_write(output, report.getvalue().encode())
    print(report.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--seed", type=int, default=927)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--count", type=int, default=16)
    parser.add_argument("--shader", type=Path)
    parser.add_argument("--alternate", action="store_true", help="brighten alternating post interiors")
    args = parser.parse_args()
    try:
        run(args.csv, args.seed, args.width, args.count, args.shader, alternate=args.alternate)
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
