"""Measure where errors occur, then A/B actual search changes on the same frames."""
import csv
import hashlib
import sys
from contextlib import ExitStack
from itertools import islice
from pathlib import Path

import cv2
import numpy as np

from experiments.bursts.scan import endpoints, frames, mae, rgba, variants
from experiments.coverage.diagnose import flow_grid
from experiments.game_library.seen import lookup
from experiments.history.evaluate import SOURCES, contours, metrics, window

HERE = Path(__file__).resolve().parent
METHODS = ("base", "skip", "extra", "both")
TIMED = ("5", "6", "16", "network-selection", "command-and-conquer")


def samples(root):
    with (HERE.parent / "game_library/tested.csv").open(encoding="utf8") as f:
        for row in csv.DictReader(f):
            if not row["scan4_start_last_stride"]:
                continue
            clip = row["id"]
            path = root / (clip + ".mp4")
            if not path.exists():
                path = root / "extra" / path.name
            if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
                raise ValueError(path)
            a, b, step = map(int, row["scan4_start_last_stride"].split(":"))
            starts = [a + step*((b-a)*i//(4*step)) for i in (1, 2, 3)]
            if any(lookup(row, s, s+4) != "EXACT" for s in starts):
                raise ValueError((clip, starts))
            needed = {s+i for s in starts for i in range(5)}
            stream = frames(path)
            seq = {i: im for i, im in enumerate(islice(stream, max(needed)+1)) if i in needed}
            stream.close()
            for j, start in enumerate(starts):
                yield clip, start, [seq[start+i] for i in range(5)], j == 1 and clip in TIMED


def full_hd(root, n):
    with (HERE.parent / "game_library/tested.csv").open(encoding="utf8") as f:
        ledger = {r["sha256"]: r for r in csv.DictReader(f)}
    for tag, path, _ in SOURCES:
        if tag not in ("hunter", "gow", "stranger", "wwe"):
            continue
        path = root/path
        row = ledger[hashlib.sha256(path.read_bytes()).hexdigest()]
        if lookup(row, 240, 240+n) != "EXACT":
            raise ValueError(row["id"])
        cap = cv2.VideoCapture(str(path))
        try:
            for _ in range(240):
                if not cap.grab():
                    raise EOFError(path)
            seq = []
            for _ in range(n+1):
                ok, im = cap.read()
                if not ok:
                    raise EOFError(path)
                im = cv2.resize(im[:im.shape[1]*9//16], (1920, 1080), interpolation=cv2.INTER_AREA)
                seq.append(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
        finally:
            cap.release()
        yield row["id"], 240, seq, True


def tiles(x, size):
    for axis in (0, 1):
        x = np.add.reduceat(x, np.arange(0, x.shape[axis], size), axis=axis)
    return x.ravel()


def square(x, y):
    return np.square(cv2.absdiff(x, y), dtype=np.int32).sum(axis=2, dtype=np.int32)


def coverage(writer, key, truth, prediction, grid, seq):
    # Each ranking is shared by all slots. Never sort by a reference at runtime.
    errors = tiles(sum(square(x, y) for x, y in zip(truth, prediction)), 24)
    pixels = tiles(np.ones(truth[0].shape[:2], np.int32), 24)
    scores = {"delta": tiles(square(seq[0], seq[-1]), 24),
              "cost": tiles(grid[..., 0] + grid[..., 2], 6),
              "oracle": errors}
    for label, values in scores.items():
        order = np.argsort(-values, kind="stable")
        for pct in (5, 10, 20):
            idx = order[:(len(order)*pct+99)//100]
            writer.writerow([*key, label, pct, len(order), len(idx), pixels.sum(),
                             pixels[idx].sum(), errors.sum(), errors[idx].sum()])
    return errors.sum()


def measure(seq, gpus, key, timed, old, quality, rank, counts, timing):
    a, b, out = endpoints(seq)
    n = len(seq)-1
    rgba(gpus["probe"], a, b, n, out)
    grid = flow_grid(gpus["probe"], a.shape, 0)
    cut = bool((grid[..., 0] >= 16384).all())
    flags = grid[..., 1::2].ravel()
    if not cut and not np.isin(flags, [0, 1, 2, 3]).all():
        raise ValueError(("probe", key))
    counts.writerow([*key, a.shape[1], a.shape[0], int(cut), len(flags),
                     *(np.count_nonzero(flags == i) for i in range(4))])
    truth = seq[1:-1]
    targets = window(seq)
    edges = [contours(im) for im in truth]
    pred = {}
    for method in METHODS:
        rgba(gpus[method], a, b, n, out)
        pred[method] = out.copy()
        rgb = np.ascontiguousarray(out[..., :3])
        if old and method == "base" and key[-1] == 1:
            for i, ref in enumerate(truth):
                if mae(rgb[i], ref) != old[(*key[:2], i+1)]:
                    raise ValueError(("historical MAE", key, i))
        stats = metrics(seq, targets, edges, rgb)
        if not cut and method == "base":
            if coverage(rank, key, truth, rgb, grid, seq) != stats[0]:
                raise ValueError(("SSE", key))
        changed = np.any(out[..., :3] != pred["base"][..., :3], axis=3).sum()
        if cut and changed:
            raise ValueError(("changed cut", key))
        l1 = sum(int(cv2.norm(x, y, cv2.NORM_L1)) for x, y in zip(rgb, truth))
        quality.writerow([*key, method, int(cut), changed, l1, *stats[:3],
                          sum(stats[3:6]), stats[6]])
    if timed and not cut:
        for i in range(-8, 40):
            for j in range(len(METHODS)):
                method = METHODS[(i+j) % len(METHODS)]
                ms = rgba(gpus[method], a, b, n, out)
                if min(ms) <= 0 or not np.array_equal(out, pred[method]):
                    raise ValueError(("timing or repeatability", key, method, i))
                if i >= 0:
                    timing.writerow([*key, i, method, *ms])


def run(root, work, dest, hd=0):
    dest.mkdir(exist_ok=True, parents=True)
    with (HERE.parent / "bursts/results/metrics.csv").open() as f:
        old = {(r["clip"], int(r["start"]), int(r["slot"])): float(r["mae"])
               for r in csv.DictReader(f)}
    with ExitStack() as stack:
        def table(name, header):
            f = stack.enter_context((dest / (name+".csv")).open("w", newline=""))
            w = csv.writer(f, lineterminator="\n")
            w.writerow(("clip start adapter " + header).split())
            return w
        quality = table("quality", "method cut changed l1 sse extra missing temporal moving")
        rank = table("coverage", "signal pct tiles selected pixels area total_sse selected_sse")
        counts = table("grid", "width height cut directions exact simple normal difficult")
        timing = table("timing", "round method flow_ms fusion_ms")
        cards = {n: stack.enter_context(variants(work, n, [*METHODS, "probe"], False))
                 for n in (1, 0)}
        for n, gpus in cards.items():
            print(n, gpus["base"].adapter, flush=True)
        for clip, start, seq, timed in (full_hd(root, hd) if hd else samples(root)):
            print(clip, start, flush=True)
            for n, gpus in cards.items():
                measure(seq, gpus, [clip, start, n], timed, None if hd else old,
                        quality, rank, counts, timing)


if __name__ == "__main__":
    cv2.setNumThreads(2)
    run(*(Path(p).resolve() for p in sys.argv[1:4]),
        hd=int(sys.argv[4]) if len(sys.argv) > 4 else 0)
