"""Aggregate saved image metrics and native GPU timestamps without local videos."""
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


def paired(rows):
    """Pool image errors, but weight each matched timing case equally."""
    print("adapter api cases delta_%[sse extra missing temporal] mean_abs_vs_d3d11 delta_%[p50 p95]")
    for adapter, api in sorted({(r["adapter"], r["api"]) for r in rows}):
        subset = [r for r in rows if (r["adapter"], r["api"]) == (adapter, api)]
        stats = ["sse", "extra", "missing", "temporal"]
        if api != "d3d11":
            stats += ["p50_ms", "p95_ms"]
        values = {}
        baseline = None
        for method in ("base", "sdk"):
            data = [r for r in subset if r["method"] == method]
            data.sort(key=lambda r: (r["case"], r["width"], r["n"]))
            keys = [(r["case"], int(r["width"]), int(r["n"])) for r in data]
            if not keys or len(set(keys)) != len(keys) or (baseline is not None and keys != baseline):
                raise ValueError("Missing, duplicate or unpaired native cases")
            baseline = keys
            values[method] = np.array([[float(r[k]) for k in stats] for r in data])
        base, sdk = values["base"], values["sdk"]
        delta = 100 * (sdk[:, :4].sum(0) / base[:, :4].sum(0) - 1)
        channels = sum(w * (w * 9 // 16) * (n-1) * 3 for _, w, n in keys)
        mae = sum(int(r["l1_vs_d3d11"]) for r in data) / channels
        times = np.median(100 * (sdk[:, 4:] / base[:, 4:] - 1), axis=0)
        print(adapter, api, len(keys), delta.round(3), round(mae, 6), times.round(3))


def repeat(rows):
    print("case width n adapter pairs delta_%[p50 p95]")
    fields = ("case", "width", "n", "adapter")
    groups = {}
    for row in rows:
        key = tuple(row[k] for k in fields)
        samples = groups.setdefault(key, {})
        index = (row["run"], row["step"])
        if index in samples:
            raise ValueError("Duplicate repeat sample")
        samples[index] = float(row["base_ms"]), float(row["sdk_ms"])
    for key, samples in groups.items():
        t = np.array(list(samples.values()))
        if not np.isfinite(t).all() or t.min() <= 0:
            raise ValueError("Invalid repeat timestamps")
        base, sdk = np.percentile(t, [50, 95], axis=0).T
        print(*key, len(t), np.round(100 * (sdk / base - 1), 3))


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
        elif path.name == "paired.csv":
            paired(rows)
        elif path.name == "repeat-d3d12.csv":
            repeat(rows)
        elif kind == "strokes":
            strokes(rows)
        elif kind in ("detail", "layers", "hud", "edges"):
            areas(rows)
