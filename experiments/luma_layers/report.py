"""Recompute matched GPU timings and quality changes from CSV."""
from pathlib import Path
import csv
import sys

import numpy as np

from experiments.luma_layers.build import METHODS, HERE


def load(folder, name):
    with (folder/(name+".csv")).open() as f:
        return list(csv.DictReader(f))


def subset(rows, card, n, m):
    return [r for r in rows if (r["adapter"], r["n"], r["method"]) == (str(card), str(n), m)]


def pct(a, b):
    return (a/b-1)*100


def timing(rows, card, n, methods, count, rounds):
    print("card rate method total_ms_p50 p95 paired_pct flow_pct p95_pct faster min_pct max_pct")
    for m in methods:
        matched = {}
        for r in subset(rows, card, n, m):
            values = matched.setdefault((r["clip"], int(r["start"])), [])
            if int(r["round"]) != len(values):
                raise ValueError(r)
            values.append([float(r["flow_ms"]), float(r["fusion_ms"])])
        if m == "base":
            order = sorted(matched)
        if sorted(matched) != order or len(order) != count:
            raise ValueError(m)
        times = np.array([matched[k] for k in order])
        if times.shape != (count, rounds, 2) or not (times > 0).all():
            raise ValueError(m)
        total = times.sum(2)
        q = np.percentile(total, (50, 95), axis=1)
        flow = np.median(times[:, :, 0], axis=1)
        if m == "base":
            ref, ref_flow = q, flow
        delta = pct(q[0], ref[0])
        print(card, n, m, *np.round(np.percentile(total, (50, 95)), 4),
              *np.round([np.median(delta), np.median(pct(flow, ref_flow)),
                         np.median(pct(q[1], ref[1]))], 3), int((delta < 0).sum()),
              round(delta.min(), 2), round(delta.max(), 2))


def score(rows, card, n, methods, count, fields, label="clip"):
    print("gpu rate method", *fields, "median_sse_pct >1% >5% worst_pct worst_case")
    for m in methods:
        records = subset(rows, card, n, m)
        keys = [(r[label], r["start"], r.get("slot", "")) for r in records]
        if len(set(keys)) != count or len(keys) != count:
            raise ValueError((card, n, m, count, len(keys)))
        stats = np.array([[int(r[k]) for k in fields] for r in records], dtype=np.int64)
        if m == "base":
            order, ref = keys, stats
            continue
        if keys != order:
            raise ValueError(m)
        valid = ref[:, 0] > 0
        if np.any(stats[~valid, 0]):
            raise ValueError("Regression on exact match")
        delta = pct(stats[valid, 0], ref[valid, 0])
        idx = np.flatnonzero(valid)[delta.argmax()]
        print(card, n, m, *np.round(pct(stats.sum(0), ref.sum(0)), 3),
              round(np.median(delta), 3), (delta > 1).sum(), (delta > 5).sum(),
              round(delta.max(), 3), "/".join(keys[idx]).rstrip("/"))


def report(root):
    fields = "sse l1 edge_l1 extra missing temporal bad".split()
    for group in ("hd", "main", "extra"):
        d = root/group
        if not (d/"quality.csv").exists():
            continue
        print(group)
        rows = load(d, "quality")
        for card in (1, 0):
            for n in ((4,) if group == "main" else (2, 4)):
                score(rows, card, n, METHODS, {"hd": 36, "main": 54, "extra": 24}[group], fields)
                if group != "extra":
                    timing(load(d, "timing"), card, n, METHODS, 4 if group == "hd" else 5, 24)
    for name in ("confirm", "series", "pq"):
        if not (root/(name+".csv")).exists():
            continue
        print(name)
        rows = load(root, name)
        for card in (1, 0):
            for n in (range(2, 7) if name == "series" else (2, 4)):
                if name == "confirm":
                    timing(rows, card, n, ("base", "two"), 7, 32)
                elif name == "series":
                    score(rows, card, n, ("base", "two"), 4*(120//n),
                          ["sse", "l1", "dark", "bright"], "scene")
                else:
                    score(rows, card, n, METHODS[:-1], 6*(n-1), ["sse", "l1"])


if __name__ == "__main__":
    report(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE/"results")
