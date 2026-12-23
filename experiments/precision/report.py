"""Report matched-window changes and pooled GPU quantiles."""
import csv
from pathlib import Path
import sys

import numpy as np

from experiments.precision.build import METHODS


def read(folder, name):
    with (folder/(name+".csv")).open() as f:
        return list(csv.DictReader(f))


def checks(folder):
    for group, methods, rates in (("micro", ["fp32", "fp16", "int32", "int8"], ["4"]),
                                  ("confirm", ["base", "mixed"], ["2", "4"])):
        data = read(folder, group)
        print(group, "gpu n method p50_ms p95_ms paired_total_pct per_clip_pct")
        for gpu in ("1", "0"):
            for n in rates:
                for method in methods:
                    samples = []
                    for clip in ("17", "2", "3", "7"):
                        rows = [r for r in data if (r["adapter"], r.get("n", "4"), r["method"],
                                                   r["clip"]) == (gpu, n, method, clip)]
                        if [int(r["round"]) for r in rows] != list(range(32)):
                            raise ValueError((group, gpu, n, method, clip))
                        if group == "micro":
                            samples.append([float(r["ms"]) for r in rows])
                        else:
                            samples.append([float(r["flow_ms"])+float(r["fusion_ms"]) for r in rows])
                    med = np.median(samples, axis=1)
                    if method == methods[0]:
                        base = med
                    delta = 100*(med/base-1)
                    print(gpu, n, method, *np.round(np.percentile(samples, (50, 95)), 5),
                          round(np.median(delta), 3), np.round(delta, 2))


def report(folder):
    quality, timing = read(folder, "quality"), read(folder, "timing")
    fields = ("sse", "edge_l1", "extra", "missing", "temporal", "bad")
    print("gpu n method p50_ms p95_ms paired_total_pct paired_flow_pct faster",
          *[f+"_pct" for f in fields], "worst_edge_pct clip/start")
    for gpu in ("1", "0"):
        for n in ("2", "4"):
            def select(rows, m):
                return [r for r in rows if (r["adapter"], r["n"], r["method"]) == (gpu, n, m)]
            for m in METHODS:
                q, t = select(quality, m), select(timing, m)
                keys = [(r["clip"], r["start"]) for r in q]
                times = []
                for clip in ("17", "2", "3", "7"):
                    rows = [r for r in t if r["clip"] == clip and r["start"] == "240"]
                    if [int(r["round"]) for r in rows] != list(range(32)):
                        raise ValueError((gpu, n, m, clip))
                    times.append([[float(r[c]) for c in ("flow_ms", "fusion_ms")] for r in rows])
                if len(set(keys)) != 12 or len(q) != 12:
                    raise ValueError((gpu, n, m))
                times = np.array(times)
                total = times.sum(axis=2)
                med = np.median(total, axis=1)
                flow = np.median(times[:, :, 0], axis=1)
                values = np.array([[int(r[k]) for k in fields] for r in q])
                if m == "base":
                    base, base_flow, truth, order = med, flow, values, keys
                if keys != order:
                    raise ValueError("Unmatched clips")
                pct = lambda x, y: 100*(x/y-1)
                worst = pct(values[:, 1], truth[:, 1])
                scores = [*np.percentile(total, (50, 95)), np.median(pct(med, base)),
                          np.median(pct(flow, base_flow)), (med < base).sum(),
                          *pct(values.sum(axis=0), truth.sum(axis=0)), worst.max()]
                print(gpu, n, m, *[f"{s:.3f}" for s in scores], "/".join(keys[worst.argmax()]))
    checks(folder)


if __name__ == "__main__":
    report(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("results"))
