"""Recompute the per-card summary from the raw CSVs without GPU access."""
import csv
from pathlib import Path
import sys

import numpy as np


def report(root, card):
    def rows(name):
        with (root / (name+".csv")).open() as f:
            return [r for r in csv.DictReader(f) if r["adapter"] == card]

    def values(items, col):
        return np.array([float(r[col]) for r in items])

    grid = rows("grid")
    q = rows("quality")
    cov = rows("coverage")
    t = rows("timing")
    assert len(grid) in (4, 54) and len(q) == 4*len(grid)
    active = [r for r in grid if r["cut"] == "0"]
    assert len(cov) == 9*len(active)
    print("adapter", card, "active", len(active), "cuts",
          [(r["clip"], r["start"]) for r in grid if r["cut"] == "1"])
    keys = ["exact", "simple", "normal", "difficult"]
    counts = np.array([values(active, k) for k in keys])
    assert np.array_equal(counts.sum(0), values(active, "directions"))
    print(keys, np.round(100*counts.sum(1)/counts.sum(), 3))
    print("Estimated change in final-level candidate count, %",
          100*(4*counts[3].sum()-7*counts[1].sum())/(8*counts.sum()-7*counts[0].sum()))
    for pct in ("5", "10", "20"):
        for sig in ("delta", "cost", "oracle"):
            rs = [r for r in cov if r["signal"] == sig and r["pct"] == pct]
            a, b = (values(rs, k) for k in ("selected_sse", "total_sse"))
            fraction = a[b > 0]/b[b > 0]*100
            print(sig, pct, "n, mean, median, pooled", len(fraction),
                  np.round([fraction.mean(), np.median(fraction), 100*a.sum()/b.sum()], 3))
    methods = ("base", "skip", "extra", "both")
    for method in methods:
        rs = [r for r in q if r["method"] == method and r["cut"] == "0"]
        columns = ["l1", "sse", "extra", "missing", "temporal"]
        data = np.array([values(rs, k) for k in columns])
        if method == "base":
            base = data
            print(columns, base.sum(1))
            continue
        diff = data[1]-base[1]
        ratio = 100*diff/np.maximum(base[1], 1)
        print(method, "pooled changes %, SSE wins/losses/ties",
              np.round(100*(data.sum(1)/base.sum(1)-1), 4),
              (diff < 0).sum(), (diff > 0).sum(), (diff == 0).sum(),
              "extremes", [(rs[i]["clip"], rs[i]["start"], round(float(ratio[i]), 3))
                           for i in (ratio.argmin(), ratio.argmax())])
    deltas = {name: [] for name in methods}
    for clip, start in dict.fromkeys((r["clip"], r["start"]) for r in t):
        info = next(r for r in active if r["clip"] == clip and r["start"] == start)
        print(clip, "simple/difficult %", np.round(
            [100*int(info[k])/int(info["directions"]) for k in ("simple", "difficult")], 1))
        for method in methods:
            rs = [r for r in t if r["clip"] == clip and r["start"] == start and r["method"] == method]
            assert sorted(int(r["round"]) for r in rs) == list(range(40))
            flow = values(rs, "flow_ms")
            total = flow+values(rs, "fusion_ms")
            pair = np.percentile(total, [50, 95])
            if method == "base":
                ref = pair
            delta = 100*(pair/ref-1)
            deltas[method].append(delta)
            print(method, "flow, total, P95, changes %",
                  np.round([np.median(flow), *pair, *delta], 4))
    for name in methods[1:]:
        print(name, "median across scene deltas (median/P95) %",
              np.round(np.median(deltas[name], axis=0), 3))


def confirm(root, card):
    def groups(name):
        out = {}
        with (root / (name+".csv")).open() as f:
            for r in csv.DictReader(f):
                if r["adapter"] == card:
                    key = (r["clip"], r["start"], r["method"])
                    out.setdefault(key, []).append(r)
        return out
    q, t = groups("quality"), groups("timing")
    assert len(q) == 64 and q.keys() == t.keys()
    cols = ["l1", "sse", "extra", "missing", "temporal"]
    times, errors = [], []
    clips = []
    for clip, start, name in q:
        if name != "base":
            continue
        clips.append(clip)
        pair, quality = [], []
        for method in ("base", "skip"):
            key = (clip, start, method)
            assert len(q[key]) == 1 and sorted(int(r["round"]) for r in t[key]) == list(range(16))
            pair.append(np.percentile([float(r["flow_ms"])+float(r["fusion_ms"])
                                       for r in t[key]], [50, 95]))
            quality.append([int(q[key][0][k]) for k in cols])
        times.append(pair)
        errors.append(quality)
    tm, err = np.array(times), np.array(errors)
    deltas = 100*(tm[:, 1]/tm[:, 0]-1)
    print("adapter", card, "median of per-window median/P95 (ms)", np.median(tm, axis=0))
    print("median changes %", np.median(deltas, axis=0), "faster", (deltas < 0).sum(0))
    print(cols, "pooled changes %", 100*(err[:, 1].sum(0)/err[:, 0].sum(0)-1))
    diffs = 100*(err[:, 1, 1]/err[:, 0, 1]-1)
    for clip in dict.fromkeys(clips):
        idx = np.array(clips) == clip
        print(clip, "timing %", np.median(deltas[idx], axis=0),
              "SSE extremes %", diffs[idx].min(), diffs[idx].max())


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("results")
    for part in ("main", "hd2", "hd4", "confirm"):
        print(part)
        for adapter in ("1", "0"):
            (confirm if part == "confirm" else report)(root/part, adapter)
