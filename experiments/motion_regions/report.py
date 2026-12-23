"""Summarize additive image errors and paired GPU timings without a GPU."""
import csv
from pathlib import Path
import sys

import numpy as np


def read(path, card):
    with path.open() as f:
        return [r for r in csv.DictReader(f) if int(r.get("adapter", card)) == card]


def delta(data, base):
    return np.round(100*(data/base-1), 4)


def summarize(rows, columns, count, with_harm=False):
    print(*columns)
    for m in dict.fromkeys(r["method"] for r in rows):
        subset = [r for r in rows if r["method"] == m]
        if len(subset) != count:
            raise ValueError((m, len(subset), count))
        data = np.array([[int(r[c]) for c in columns] for r in subset])
        sums = data.sum(0)
        if m == "base":
            baseline = data
            reference = sums
            print("base", sums)
            continue
        print(m, delta(sums, reference), end=" ")
        if with_harm:
            change = data[:, 2]-baseline[:, 2]
            print("edge wins/losses/ties", *(int(a.sum()) for a in
                  (change < 0, change > 0, change == 0)), "recover/harm",
                  *(sum(int(r[c]) for r in subset) for c in ("recover", "harm")))
            ratio = 100*change/np.maximum(baseline[:, 2], 1)
            print("  edge extremes", [(subset[i]["clip"], subset[i]["start"],
                                       round(float(ratio[i]), 3))
                                      for i in (ratio.argmin(), ratio.argmax())])
        else:
            print()


def timings(rows, count, methods, rounds=24):
    keys = sorted({(r["clip"], r["start"]) for r in rows})
    if len(keys) != count or {r["method"] for r in rows} != methods:
        raise ValueError(keys)
    for m in dict.fromkeys(r["method"] for r in rows):
        stats = []
        for key in keys:
            samples = [r for r in rows if (r["clip"], r["start"]) == key and r["method"] == m]
            if sorted(int(r["round"]) for r in samples) != list(range(rounds)):
                raise ValueError((m, key))
            flow, fusion = np.array([[float(r[c]) for r in samples] for c in ("flow_ms", "fusion_ms")])
            if min(flow.min(), fusion.min()) <= 0:
                raise ValueError("GPU time")
            stats.append([np.median(flow), *np.percentile(flow+fusion, [50, 95])])
        data = np.array(stats)
        if m == "base":
            ref = data
        changes = 100*(data/ref-1)
        print(m, "ms flow/total/P95", np.round(np.median(data, 0), 4), "changes %",
              np.round(np.median(changes, 0), 3), "per-window total %", np.round(changes[:, 1], 2))


def report(path, card):
    hd = path.name == "hd"
    print(path.name, card)
    q = read(path/"quality.csv", card)
    t = read(path/"timing.csv", card)
    for n, count in (((2, 36), (4, 36), (3, 1)) if hd else ((4, 54),)):
        print(n, "x")
        rows = [r for r in q if int(r["n"]) == n]
        keys = [(r["clip"], r["start"]) for r in rows if r["method"] == "base"]
        methods = set(r["method"] for r in rows)
        if len(methods) != 4 or len(set(keys)) != count or any(
                [(r["clip"], r["start"]) for r in rows if r["method"] == m] != keys
                for m in methods):
            raise ValueError("Window mismatch")
        summarize(rows, ("l1", "sse", "edge_l1", "extra", "missing", "temporal", "bad"), count, True)
        if n != 3:
            timings([r for r in t if int(r["n"]) == n], 4 if hd else 5, methods)
    if hd:
        regions = read(path/"regions.csv", card)
        for region, frame in (("head", 69), ("shoulder", 69), ("axe", 69),
                              ("border", 189), ("rope", 274)):
            rows = [r for r in regions if r["region"] == region]
            print(region, "all phases")
            summarize(rows, ("l1", "bad"), 2 if frame == 69 else 3)
            print(region, frame)
            summarize([r for r in rows if int(r["frame"]) == frame], ("l1", "bad"), 1)
        print("synthetic")
        summarize(read(path/f"objects-{card}.csv", card),
                  ("wide", "thin", "exposed", "common"), 18)


def compare(root):
    for name in ("hd/quality", "hd/regions", "hd/objects-1", "hd/objects-0", "main/quality"):
        def control(folder):
            with (root/folder/(name+".csv")).open() as f:
                return [r for r in csv.DictReader(f) if r["method"] in ("base", "dual")]
        if control("first") != control("second"):
            raise ValueError(("Repeated control mismatch", name))
    print("Repeated base and dual measurements match.")


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("results")
    batches = [root/"first", root/"second"] if (root/"first").exists() else [root]
    if len(batches) == 2:
        compare(root)
    for batch in batches:
        print(batch.name)
        for group in sys.argv[2:] or ("hd", "main"):
            for adapter in (1, 0):
                report(batch/group, adapter)
    if (root/"repeat.csv").exists():
        for card in (1, 0):
            print("repeat", card, "clips 16, 5")
            timings(read(root/"repeat.csv", card), 2, {"base", "local", "wide"}, 48)
