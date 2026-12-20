"""Recompute pooled coverage percentages from the small numeric reports."""
import argparse
import csv
from pathlib import Path

import numpy as np


def load(path):
    with path.open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def show(label, rows):
    def total(field):
        return sum(float(row[field]) for row in rows)

    def pct(num, den):
        return round(100 * total(num) / total(den), 2) if total(den) else None

    print(label, len(rows), pct("selected", "pixels"), pct("hit_bad", "bad"),
          pct("hit_extra", "extra") if "extra" in rows[0] else "-",
          pct("hit_missing", "missing") if "missing" in rows[0] else "-",
          pct("hit_bad", "selected"), pct("bad", "pixels"))


def compare(rows, name):
    baseline = [r for r in rows if r["method"] == "base"]
    for method in sorted({r["method"] for r in rows} - {"base"}):
        trial = [r for r in rows if r["method"] == method]
        if [(r["case"], r["n"]) for r in trial] != [(r["case"], r["n"]) for r in baseline]:
            raise ValueError("Mismatched trial reports")
        def delta(key):
            x, y = [sum(int(r[key]) for r in part) for part in (baseline, trial)]
            return round((y/x - 1)*100, 3) if x else None
        print(name, method, len(trial), *(delta(k) for k in ("sse", "extra", "missing", "temporal")))


def performance(path, adapter):
    print("group method count sse% extra% missing% temporal%")
    for split in ("synthetic", "screen", "check"):
        rows = load(path / f"trial-{split}-{adapter}.csv")
        if split == "synthetic":
            compare([r for r in rows if r["case"] == "bar/4"], "bar4")
            rows = [r for r in rows if r["case"].startswith("strips/")]
        compare(rows, split)
    rows = load(path / f"gpu-{adapter}.csv")
    compare(rows, "gpu")
    for r in rows:
        if r["head"]:
            print("GoW", r["method"], r["head"], r["shoulder"], r["axe"])
    times = load(path / f"timing-{adapter}.csv")
    print("scene n base_p50 base_p95 alt_p50 alt_p95 delta%")
    for key in sorted({(r["case"], r["n"]) for r in times}):
        values = []
        for method in ("base", "alternate"):
            series = [float(r["flow"])+float(r["fusion"]) for r in times
                      if (r["case"], r["n"]) == key and r["method"] == method]
            if len(series) != 32:
                raise ValueError("Missing samples")
            values.extend(np.percentile(series, [50, 95]))
        print(*key, *np.round(values, 3), round((values[2]/values[0]-1)*100, 2))


def report(path, adapter):
    data = load(path / f"scores-{adapter}.csv")
    all_frames = [r for r in data if r["region"] == "all"]
    print("adapter", adapter, "windows", len({r["case"] for r in all_frames}))
    print("group samples area% bad_recall% extra_recall% missing_recall% precision% prevalence%")
    for signal in ("change", "geometry", "color", "mixed"):
        rows = [r for r in all_frames if r["signal"] == signal]
        show(signal, rows)
        show(signal + "/other", [r for r in rows if r["case"] != "gow/68"])
    for n in sorted({r["rate"] for r in all_frames}):
        show(n, [r for r in all_frames if r["rate"] == n and r["signal"] == "color"])
    for region in ("all", "head", "shoulder", "axe"):
        show("69/" + region, [r for r in data if r["region"] == region and r["signal"] == "color"
                              and r["case"] == "gow/68" and r["rate"] == "3" and r["step"] == "1"])
    layers = load(path / f"layers-{adapter}.csv")
    for region in ("wide", "thin", "A_only", "B_only", "both", "neither"):
        show(region, [r for r in layers if r["region"] == region and r["signal"] == "color"
                      and r["object"] != r["camera"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    for index in (1, 0):
        report(args.folder, index)
        performance(args.folder, index)
