"""Score motion diagnostics at equal area. References are used only for grading."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import flow_grid
from experiments.history.evaluate import clips
from experiments.side11.bench import variants
from frayxel.sequences import contours

# Fixed 1080p boxes from the frame 69 comparison. Each includes some background.
BOXES = {"head": (429, 270, 173, 129), "shoulder": (542, 412, 191, 177),
         "axe": (259, 510, 163, 182)}


def tiles(data):
    h, w = data.shape[:2]
    if h % 8 or w % 8:
        raise ValueError("Use whole 8x8 tiles")
    return cv2.resize(data.astype(np.float32), (w//8, h//8), interpolation=cv2.INTER_AREA)


def signals(rgb):
    geo, photo, change = cv2.split(tiles(rgb))
    mix = (geo + 2 * np.minimum(255, 4 * photo)) / 3
    return {"change": change, "geometry": geo, "color": photo, "mixed": mix}


def select(score, fraction=0.2):
    """Split ties uniformly so flat areas have no raster-order bias."""
    if not 0 < fraction <= 1:
        raise ValueError("Expected fraction in (0,1]")
    budget = score.size * fraction
    k = score.size - int(np.ceil(budget))
    cut = np.partition(score.ravel(), k)[k]
    high, ties = score > cut, score == cut
    return high + ties * ((budget - high.sum()) / ties.sum())


def errors(generated, truth):
    bad = cv2.absdiff(generated, truth).max(axis=2) > 32
    edges, band = contours(truth)
    predicted, covered = contours(generated)
    return bad, predicted > band, edges > covered


def score_frame(writer, key, maps, masks, regions):
    h, w = masks[0].shape
    counts = np.stack([tiles(m)*64 for m in masks])
    totals = counts.sum(axis=(1, 2), dtype=np.float64)
    for name, score in maps.items():
        selected = select(score)
        hits = (counts * selected).sum(axis=(1, 2))
        writer.writerow([*key, "all", name, h*w, round(selected.sum()*64, 3),
                         *map(int, totals), *np.round(hits, 3)])
        if regions:
            full = cv2.resize(selected, (w, h), interpolation=cv2.INTER_NEAREST)
            for region, (x, y, width, height) in regions.items():
                area = np.s_[y:y+height, x:x+width]
                m = full[area]
                writer.writerow([*key, region, name, m.size, round(m.sum(), 3),
                                 *(int(v[area].sum()) for v in masks),
                                 *(round((v[area]*m).sum(), 3) for v in masks)])


def render(gpus, a, b, n):
    frames = gpus["base"].interpolate_batch(a, b, n)
    data = gpus["confidence"].interpolate_batch(a, b, n)
    grids = [flow_grid(gpus[k], a.shape, 0) for k in ("base", "confidence")]
    if not np.array_equal(*grids):
        raise RuntimeError("Probe changed the flow grid")
    return frames, data


def sanity(gpus):
    a = np.full((72, 128, 3), 120, np.uint8)
    for b in (a, np.full_like(a, 145)):
        _, out = render(gpus, a, b, 3)
        if not np.all(out[..., 2] == cv2.absdiff(a, b)[..., 0]):
            raise RuntimeError("Unexpected endpoint difference")
        if np.any(out[..., 0]) or (b is a and np.any(out)):
            raise RuntimeError("Unexpected stationary motion")
    _, cut = render(gpus, np.zeros_like(a), np.full_like(a, 255), 4)
    if np.any(cut):
        raise RuntimeError("Cut must not produce motion diagnostics")


def run(args):
    cv2.setNumThreads(2)
    dest = args.folder / f"scores-{args.adapter}.csv"
    with variants(args.folder, args.adapter, ["base", "confidence"], False) as gpus:
        sanity(gpus)
        with dest.open("w", newline="", encoding="utf8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow("case rate step region signal pixels selected bad extra missing hit_bad hit_extra hit_missing".split())
            for case, _, frames in clips(args.clips, args.rates, 1920, "all"):
                n = len(frames)-1
                generated, probe = render(gpus, frames[0], frames[-1], n)
                preview = case == "gow/68" and n == 3
                for i, (pred, rgb) in enumerate(zip(generated, probe), 1):
                    maps = signals(rgb)
                    truth = frames[i]
                    masks = errors(pred, truth)
                    score_frame(writer, (case, n, i), maps, masks, BOXES if preview else {})
                    if preview:
                        np.savez_compressed(args.folder / f"frame-{68+i}-{args.adapter}.npz",
                                            truth=truth, pred=pred, bad=tiles(masks[0]), **maps)
                f.flush()
                print(case, n, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("clips", type=Path)
    parser.add_argument("--adapter", type=int, default=1)
    parser.add_argument("--rates", type=int, nargs="+", default=[2, 3, 4, 5, 6])
    run(parser.parse_args())
