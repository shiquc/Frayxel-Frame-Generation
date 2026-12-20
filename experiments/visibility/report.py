"""Aggregate saved quality and D3D11 timestamp CSVs without local videos."""
import argparse
import csv
from pathlib import Path

import numpy as np

from experiments.occlusion.report import read_scores


def quality(rows):
    cases, scores = read_scores(rows)
    print("n method batches delta_%[sse extra missing temporal] improved worse unchanged")
    for n in (None, 2, 3, 4):
        subset = [c for c in cases if n is None or c[2] == n]
        if not subset:
            continue
        for name, data in scores.items():
            matrix = np.stack([sum(data[(*c, step)] for step in range(1, c[2]+1)) for c in subset])
            if name == "base":
                baseline = matrix
                continue
            diff = matrix - baseline
            print(n or "all", name, len(subset),
                  np.round(100 * diff.sum(0) / baseline.sum(0), 3),
                  (diff < 0).sum(0), (diff > 0).sum(0), (diff == 0).sum(0))


def timing(rows):
    print("width n method pairs p50_ms p95_ms delta_p50_% fusion_p50_ms")
    for width, n in sorted({(r["width"], r["n"]) for r in rows}):
        subset = [r for r in rows if (r["width"], r["n"]) == (width, n)]
        for name in dict.fromkeys(["base", *(r["method"] for r in subset)]):
            times = {}
            for r in subset:
                if r["method"] == name:
                    key = (r["case"], r["round"])
                    if key in times:
                        raise ValueError(f"Duplicate sample for {name} {key}")
                    times[key] = float(r["flow"]), float(r["fusion"])
            values = np.array(list(times.values()))
            if not times or not np.isfinite(values).all() or np.min(values) <= 0:
                raise ValueError("Missing or invalid GPU timestamps")
            p50, p95 = np.percentile(values.sum(1), [50, 95])
            if name == "base":
                ref, keys = p50, times.keys()
            if times.keys() != keys:
                raise ValueError(f"Unpaired measurements for {name}")
            print(width, n, name, len(times), round(p50, 4), round(p95, 4),
                  round(100*(p50/ref-1), 2), round(np.median(values[:, 1]), 4))


def areas(rows):
    key = "area" if "area" in rows[0] else "region"
    print("region method pixels MAE delta_MAE_% delta_bad32_% changed")
    for area in dict.fromkeys(r[key] for r in rows):
        subset = [r for r in rows if r[key] == area]
        for name in dict.fromkeys(["base", *(r["method"] for r in subset)]):
            samples = [r for r in subset if r["method"] == name]
            count, error, bad, changed = [sum(int(r.get(k, 0)) for r in samples)
                                          for k in ("pixels", "abs_rgb", "bad32", "changed")]
            if name == "base":
                size, ref, severe = count, error, bad
            if count != size:
                raise ValueError(f"Unequal pixel counts for {area}")
            if count:
                print(area, name, count, round(error/(3*count), 4),
                      round(100*(error/ref-1), 3) if ref else "-",
                      round(100*(bad/severe-1), 3) if severe else "-",
                      changed if "changed" in rows[0] else "-")


def strokes(rows):
    print("changed strokes: n step area method changed max_delta better worse lost_exact")
    for r in rows:
        if int(r["changed"]):
            print(*(r[k] for k in "n step area method changed max_delta better worse lost_exact".split()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=Path(__file__).with_name("results"))
    for path in sorted(p.parse_args().folder.glob("*.csv")):
        kind = path.name.split("-")[0]
        with path.open(newline="") as f:
            rows = list(csv.DictReader(f))
        print(path.name)
        if kind in ("full", "sample"):
            quality(rows)
        elif kind == "timing":
            timing(rows)
        elif kind == "strokes":
            strokes(rows)
        elif kind in ("detail", "layers", "hud", "edges"):
            areas(rows)
