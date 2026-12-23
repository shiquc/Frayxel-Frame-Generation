"""Recompute the paired deltas and check per-frame-group consistency."""
import csv
from pathlib import Path
import sys

import numpy as np

from experiments.middle_screen.build import METHODS


def read(path, card):
    with path.open() as f:
        return [row for row in csv.DictReader(f) if int(row["adapter"]) == card]


def report(root, part, card):
    quality = read(root/part/"quality.csv", card)
    times = read(root/part/"timing.csv", card)
    nr = 12 if part == "confirm" else 24
    count = {"confirm": 32, "hd2": 4, "hd4": 4, "main": 54}[part]
    timed = 5 if part == "main" else count
    key = lambda r: (r["clip"], r["start"])
    cases = sorted(set(map(key, times)))
    if len(cases) != timed or len(times) != timed*nr*len(METHODS):
        raise ValueError("Incomplete GPU timing set")
    if len(quality) != count*len(METHODS) or len(set(map(key, quality))) != count:
        raise ValueError("Incomplete quality set")
    ref = {key(r): r for r in quality if r["method"] == "base"}
    print(part, card, "timed", timed, "frames", sum(int(r["n"])-1 for r in ref.values()))
    stats = {}
    for name in METHODS:
        rows = [r for r in quality if r["method"] == name]
        if len(rows) != count or set(map(key, rows)) != ref.keys():
            raise ValueError("Window mismatch")
        for r in rows:
            if r["reference"] != "base":
                raise ValueError("Bad reference")
            if int(r["changed"]) == 0:
                for field in ("sse", "l1", "extra", "missing", "temporal", "moving", "max_delta"):
                    if r[field] != ref[key(r)][field]:
                        raise ValueError((key(r), name, field))
        data = []
        for pair in cases:
            runs = [r for r in times if r["method"] == name and key(r) == pair]
            if sorted(int(r["round"]) for r in runs) != list(range(nr)):
                raise ValueError((pair, name, "rounds"))
            flow, fusion = np.array([[float(r[k]) for r in runs] for k in ("flow_ms", "fusion_ms")])
            if min(flow.min(), fusion.min()) <= 0:
                raise ValueError("Bad GPU time")
            data.append([np.median(flow), *np.percentile(flow+fusion, [50, 95])])
        stats[name] = np.array(data)
        print(name, "changed pixels", sum(int(r["changed"]) for r in rows), "peak",
              max(int(r["max_delta"]) for r in rows), "ms", np.round(np.median(stats[name], 0), 4))
    for method, other in [(m, "base") for m in METHODS[1:]] + [
            (m, "split") for m in METHODS[2:]] + [("ring", "flat"), ("rows", "small")]:
        change = 100*(stats[method]/stats[other]-1)
        print(method, "vs", other, "flow / total / P95 %", np.round(np.median(change, 0), 3),
              "faster", (change[:, 1] < 0).sum(), "range", np.round(
                  [change[:, 1].min(), change[:, 1].max()], 3))


def repeat(root, card):
    runs = read(root/"repeat.csv", card)
    clips = sorted({r["clip"] for r in runs})
    if len(clips) != 4:
        raise ValueError("Missing repeat clip")
    data = {}
    for method in ("split", "rows", "ring", "small"):
        data[method] = []
        for clip in clips:
            rows = [r for r in runs if r["clip"] == clip and r["method"] == method]
            if sorted(int(r["round"]) for r in rows) != list(range(48)):
                raise ValueError("Missing repeat round")
            if [sum(int(r["position"]) == i for r in rows) for i in range(4)] != [12]*4:
                raise ValueError("Unbalanced order")
            flow, fusion = np.array([[float(r[k]) for r in rows] for k in ("flow_ms", "fusion_ms")])
            data[method].append([np.median(flow), *np.percentile(flow+fusion, [50, 95])])
        data[method] = np.array(data[method])
        delta = 100*(data[method]/data["split"]-1)
        print("repeat", card, method, "vs split flow / total / P95 %",
              np.round(np.median(delta, 0), 3), clips, np.round(delta[:, 1], 3))


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("results")
    for part in sys.argv[2:] or ("hd2", "hd4", "confirm", "main", "stress", "repeat"):
        for card in (1, 0):
            if part == "repeat":
                repeat(root, card)
            elif part == "stress":
                rows = read(root/"stress.csv", card)
                for name in METHODS:
                    rs = [r for r in rows if r["method"] == name]
                    if len(rs) != 24:
                        raise ValueError("Missing synthetic cases")
                    print("stress", card, name, "changed", sum(int(r["changed"]) for r in rs))
            else:
                report(root, part, card)
