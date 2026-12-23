"""Paired 1080p 2x follow-up on eight different windows per recording."""
import csv
from contextlib import ExitStack
import hashlib
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.sparse_budget.check import HERE, SOURCES, lookup, rgba, variants, metrics, window, contours


def cases(root):
    with (HERE.parent / "game_library/tested.csv").open(encoding="utf8") as f:
        ledger = {r["sha256"]: r for r in csv.DictReader(f)}
    for tag, path, _ in SOURCES:
        if tag not in ("hunter", "gow", "stranger", "wwe"):
            continue
        path = root/path
        row = ledger[hashlib.sha256(path.read_bytes()).hexdigest()]
        starts = range(186, 300, 16)
        if any(lookup(row, t, t+2) != "EXACT" for t in starts):
            raise ValueError(path)
        cap = cv2.VideoCapture(str(path))
        try:
            pos = 0
            for start in starts:
                while pos < start:
                    if not cap.grab():
                        raise EOFError(path)
                    pos += 1
                seq = []
                for _ in range(3):
                    ok, im = cap.read()
                    if not ok:
                        raise EOFError(path)
                    pos += 1
                    im = cv2.resize(im[:im.shape[1]*9//16], (1920, 1080), interpolation=cv2.INTER_AREA)
                    seq.append(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
                yield row["id"], start, seq
        finally:
            cap.release()


def run(root, work, dest):
    dest.mkdir(exist_ok=True, parents=True)
    names = ("base", "skip")
    with ExitStack() as stack:
        cards = {n: stack.enter_context(variants(work, n, names, False)) for n in (1, 0)}
        def writer(name, cols):
            f = stack.enter_context((dest/(name+".csv")).open("w", newline=""))
            table = csv.writer(f, lineterminator="\n")
            table.writerow(("clip start adapter method " + cols).split())
            return table
        q = writer("quality", "changed l1 sse extra missing temporal moving")
        t = writer("timing", "round flow_ms fusion_ms")
        for clip, start, seq in cases(root):
            print(clip, start, flush=True)
            a, b = [cv2.cvtColor(im, cv2.COLOR_RGB2RGBA) for im in seq[::2]]
            out = np.empty((1, *a.shape), np.uint8)
            targets, edges = window(seq), [contours(seq[1])]
            for card, gpus in cards.items():
                pred = {}
                for i in range(-4, 16):
                    for method in names[::(-1 if i % 2 else 1)]:
                        ms = rgba(gpus[method], a, b, 2, out)
                        if i == -4:
                            pred[method] = out.copy()
                        if min(ms) <= 0 or not np.array_equal(out, pred[method]):
                            raise ValueError((clip, start, card, method, i))
                        if i >= 0:
                            t.writerow([clip, start, card, method, i, *ms])
                for method in names:
                    rgb = np.ascontiguousarray(pred[method][..., :3])
                    stats = metrics(seq, targets, edges, rgb)
                    changed = np.any(rgb != pred["base"][..., :3], axis=3).sum()
                    l1 = int(cv2.norm(rgb[0], seq[1], cv2.NORM_L1))
                    q.writerow([clip, start, card, method, changed, l1, *stats[:3],
                                sum(stats[3:6]), stats[6]])


if __name__ == "__main__":
    cv2.setNumThreads(2)
    run(*(Path(p).resolve() for p in sys.argv[1:]))
