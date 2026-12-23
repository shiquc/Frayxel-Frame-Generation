"""Same input pairs and devices as the sparse budget screen, with byte comparisons."""
import csv
from contextlib import ExitStack
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.direction.validate import guards
from experiments.sparse_budget.check import (HERE, contours, endpoints, full_hd, metrics, rgba,
                                             samples, variants, window)
from experiments.sparse_budget.confirm import cases
from experiments.sparse_candidates.build import FOLLOWUP, TRIALS


def windows(root, part):
    if part == "confirm":
        for clip, start, seq in cases(root):
            yield clip, start, seq, True
    elif part == "main":
        yield from samples(root/"frayxel-game-library")
    else:
        yield from full_hd(root, int(part[-1]))


def run(root, work, dest, part, methods, rounds):
    dest.mkdir(parents=True, exist_ok=True)
    with (HERE/"results"/part/"quality.csv").open() as f:
        old = {(r["clip"], int(r["start"]), int(r["adapter"]), r["method"]): int(r["sse"])
               for r in csv.DictReader(f)}
    with ExitStack() as stack:
        def writer(name, columns):
            f = stack.enter_context((dest/(name+".csv")).open("w", newline=""))
            w = csv.writer(f, lineterminator="\n")
            w.writerow(("clip start adapter method " + columns).split())
            return w
        quality = writer("quality", "reference width height n changed max_delta l1 sse "
                         "extra missing temporal moving")
        timing = writer("timing", "round flow_ms fusion_ms")
        cards = {n: stack.enter_context(variants(work, n, methods, False)) for n in (1, 0)}
        for n, gpus in cards.items():
            if part == "hd2":
                guards(gpus)
            print(part, n, gpus["base"].adapter, flush=True)
        for clip, start, seq, timed in windows(root, part):
            a, b, out = endpoints(seq)
            n = len(seq)-1
            print(clip, start, n, timed, flush=True)
            targets = window(seq)
            edges = [contours(im) for im in seq[1:-1]]
            for card, gpus in cards.items():
                key = (clip, start, card)
                preds = {}
                for name in methods:
                    rgba(gpus[name], a, b, n, out)
                    preds[name] = out.copy()
                if timed:
                    # Cycle the first method. Reverse the direction after each full cycle.
                    for i in range(-len(methods), rounds):
                        step = -1 if (i//len(methods)) % 2 else 1
                        for j in range(len(methods)):
                            name = methods[(i+j*step) % len(methods)]
                            ms = rgba(gpus[name], a, b, n, out)
                            if min(ms) <= 0 or not np.array_equal(out, preds[name]):
                                raise ValueError(("repeat", key, name, i))
                            if i >= 0:
                                timing.writerow([*key, name, i, *ms])
                scores = {}
                for name, pred in preds.items():
                    ref = "skip" if name in ("stack", "split_skip") else "base"
                    changed = peak = 0
                    if not np.array_equal(pred, preds[ref]):
                        delta = cv2.absdiff(pred.reshape(-1, 4), preds[ref].reshape(-1, 4))
                        changed = np.count_nonzero(delta.max(axis=1))
                        peak = int(delta.max())
                    if changed or name == ref:
                        rgb = np.ascontiguousarray(pred[..., :3])
                        s = metrics(seq, targets, edges, rgb)
                        l1 = sum(int(cv2.norm(x, y, cv2.NORM_L1)) for x, y in zip(rgb, seq[1:-1]))
                        scores[name] = (l1, *s[:3], sum(s[3:6]), s[6])
                    else:
                        scores[name] = scores[ref]
                    if name in ("base", "skip") and scores[name][1] != old[(*key, name)]:
                        raise ValueError(("historical SSE", key, name))
                    quality.writerow([*key, name, ref, a.shape[1], a.shape[0], n,
                                      changed, peak, *scores[name]])


if __name__ == "__main__":
    cv2.setNumThreads(2)
    root, work, dest = (Path(p).resolve() for p in sys.argv[1:4])
    followup = sys.argv[4] == "--split"
    methods = ("base", "skip") + (FOLLOWUP if followup else TRIALS)
    for part in sys.argv[5 if followup else 4:]:
        run(root, work, dest/part, part, methods,
            12 if part == "confirm" else 24)
