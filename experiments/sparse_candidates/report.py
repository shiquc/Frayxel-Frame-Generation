"""Summarize paired per-window GPU times and exact output comparisons."""
import csv
from pathlib import Path
import sys

import numpy as np


def report(path, card):
    def read(file):
        with (path/(file+".csv")).open() as f:
            return [r for r in csv.DictReader(f) if r["adapter"] == card]
    q, t = read("quality"), read("timing")
    methods = list(dict.fromkeys(r["method"] for r in q))
    pairs = list(dict.fromkeys((r["clip"], r["start"]) for r in t))
    if len(pairs) != {"hd2": 4, "hd4": 4, "confirm": 32, "main": 5}[path.name]:
        raise ValueError("Incomplete timing set")
    expected = 54 if path.name == "main" else len(pairs)
    if len(q) != expected * len(methods) or len(methods) not in (4, 6):
        raise ValueError("Incomplete quality set")
    print(path.name, "GPU", card, len(pairs), "timed pairs")
    for name in methods:
        rows = [r for r in q if r["method"] == name]
        if len({(r["clip"], r["start"]) for r in rows}) != expected:
            raise ValueError("Invalid window list")
        print(name, "windows", len(rows), "frames", sum(int(r["n"])-1 for r in rows),
              "changed pixels vs", rows[0]["reference"], sum(int(r["changed"]) for r in rows),
              "max channel difference", max(int(r["max_delta"]) for r in rows))
        cols = ("sse", "extra", "missing", "temporal")
        scores = np.array([sum(int(r[k]) for r in rows) for k in cols])
        if name == "base":
            base = scores
        else:
            print("  SSE, extra, missing, temporal vs base (%)",
                  np.round(100*(scores/base-1), 5))
    times = {}
    for name in methods:
        data = []
        for clip, start in pairs:
            runs = [r for r in t if (r["clip"], r["start"], r["method"]) == (clip, start, name)]
            flow = np.array([float(r["flow_ms"]) for r in runs])
            fusion = np.array([float(r["fusion_ms"]) for r in runs])
            if sorted(int(r["round"]) for r in runs) != list(range(12 if path.name == "confirm" else 24)):
                raise ValueError((name, card, clip, start))
            if min(flow.min(), fusion.min()) <= 0:
                raise ValueError("Invalid timestamp")
            data.append([np.median(flow), *np.percentile(flow+fusion, [50, 95])])
        times[name] = np.array(data)
    for name in methods:
        for ref in (("base", "skip") if name in ("stack", "split_skip") else ("base",)):
            delta = 100*(times[name]/times[ref]-1)
            print(name, "vs", ref, "median flow/total/P95 (ms)", np.round(np.median(times[name], 0), 5),
                  "changes (%)", np.round(np.median(delta, 0), 3), "faster", (delta[:, 1] < 0).sum(),
                  "range", np.round([delta[:, 1].min(), delta[:, 1].max()], 3))


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("results")
    folders = [root/"first", root/"follow"] if (root/"first").is_dir() else [root]
    for folder in folders:
        print(folder.name)
        for p in sys.argv[2:] or ("hd2", "hd4", "confirm", "main"):
            for adapter in ("1", "0"):
                report(folder/p, adapter)
