"""Aggregate matched windows only. Relative changes are computed from pooled errors."""
import argparse
import csv
from pathlib import Path

import numpy as np


def read(folder, name):
    with (folder / (name + ".csv")).open(newline="") as f:
        return list(csv.DictReader(f))


def summarize(rows, columns):
    groups = {}
    for r in rows:
        key = tuple(r.get(k) for k in ("case", "width", "n", "seed", "angle"))
        mode = int(r.get("mode", r.get("method")))
        data = groups.setdefault(mode, {})
        if key in data:
            raise ValueError("Duplicate measurement")
        r["temporal"] = sum(int(r.get(k, 0)) for k in ("enter", "inner", "exit"))
        data[key] = [int(r[k] or 0) for k in columns]
    ref = groups.pop(0)
    base = np.array(list(ref.values()), dtype=np.int64)
    print("mode", *columns, "better worse equal")
    print("base", *base.sum(axis=0))
    for mode, group in groups.items():
        if group.keys() != ref.keys():
            raise ValueError("Incomplete comparison")
        test = np.array([group[k] for k in ref], dtype=np.int64)
        d = test - base
        change = 100 * d.sum(axis=0) / np.maximum(1, base.sum(axis=0))
        print(mode, *change.round(4), *(int(x.sum()) for x in
                                       (d[:, 0] < 0, d[:, 0] > 0, d[:, 0] == 0)))


def main(folder):
    cols = "temporal sse extra missing flip spike enter inner exit".split()
    for name in ("screen", "check", "high", "radeon", "sequence", "geometry"):
        if not (folder / (name + ".csv")).exists():
            continue
        rows = read(folder, name)
        print(name)
        if name == "geometry":
            summarize(rows, "yaw center_bad side_bad object body fingers total".split())
        elif name == "sequence":
            for kind in ("move", "reverse", "stop", "clip"):
                print(kind)
                summarize([r for r in rows if r["kind"] == kind], cols + ["center_bad", "side_bad"])
        else:
            summarize(rows, cols)
    if (folder / "boundaries.csv").exists():
        rows = read(folder, "boundaries")
        print("clip mode cells flips speed_jumps mean_change")
        for clip in ("all", "gow", "spider", "skyrim"):
            for mode in ("0", "3", "13", "23"):
                g = [r for r in rows if r["mode"] == mode and clip in ("all", r["case"])]
                cells, flips, jumps = (sum(int(r[k]) for r in g) for k in ("cells", "flip", "speed"))
                print(clip, mode, cells, flips, jumps, round(sum(float(r["delta_sum"]) for r in g)/cells, 5))
    if (folder / "timing.csv").exists():
        rows = read(folder, "timing")
        print("adapter width mode flow_p50 total_p50 total_p95")
        for key in sorted(set((r["adapter"], r["width"], r["mode"]) for r in rows)):
            g = [r for r in rows if (r["adapter"], r["width"], r["mode"]) == key]
            print(*key, round(np.median([float(r["flow_ms"]) for r in g]), 4),
                  *np.percentile([float(r["total_ms"]) for r in g], [50, 95]).round(4))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    main(p.parse_args().folder)
