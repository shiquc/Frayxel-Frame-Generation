"""Validate matched trials and summarize GPU time for the two versions."""
import argparse
import csv
from itertools import product
from pathlib import Path

import numpy as np


def summarize(path):
    scene, width, adapter = path.stem.split("-")
    with path.open(newline="") as f:
        data = list(csv.DictReader(f))
    samples = {}
    for r in data:
        key = tuple(int(r[k]) for k in ("fast", "rate", "round", "tiled"))
        times = float(r["flow"]), float(r["fusion"])
        if (key in samples or r["adapter"] != adapter or r["width"] != width or
                int(r["height"]) != int(width)*9//16 or not all(np.isfinite(t) and t>0 for t in times)):
            raise ValueError(f"Invalid or duplicate sample in {path.name}")
        samples[key] = times
    count = len(samples)//16
    if (count < 16 or count%2 or
            samples.keys() != set(product(range(2), range(3,7), range(count), range(2)))):
        raise ValueError(f"Missing or unpaired samples in {path.name}")
    for fast, n in product(range(2), range(3,7)):
        times = np.array([[samples[fast,n,i,k] for i in range(count)] for k in range(2)])
        totals = times.sum(axis=2)
        fusion = np.median(times[:,:,1], axis=1)
        med, p95 = np.percentile(totals, [50,95], axis=1)
        change = [(v[1]/v[0]-1)*100 for v in (fusion, med, p95)]
        yield [scene, adapter, width, fast, n, count,
               *[round(float(x), 5) for x in (*fusion, *med, *p95, *change)]]


def report(folder, output):
    rows = []
    for scene, w, adapter in product(("gow", "spider", "cut"), (1920,2560,3840), (1,0)):
        if scene == "cut" and w != 3840:
            continue
        rows.extend(summarize(folder / f"{scene}-{w}-{adapter}.csv"))
    with output.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(("scene adapter width fast rate rounds base_fusion tile_fusion base_p50 "
                         "tile_p50 base_p95 tile_p95 fusion_pct p50_pct p95_pct").split())
        writer.writerows(rows)


def grouped(folder):
    """Recompute the split from the numeric records alone."""
    with (folder / "markers.csv").open(newline="") as f:
        markers = {(r["scene"], r["adapter"], r["width"], r["fast"]): int(r["cut"])
                   for r in csv.DictReader(f)}
    groups = {}
    with (folder / "summary.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            scene, gpu, w, fast = (r[k] for k in ("scene", "adapter", "width", "fast"))
            cut = scene == "cut" or markers[scene, gpu, w, fast]
            group = groups.setdefault((gpu, w, int(cut)), [])
            group.append([float(r[k]) for k in ("fusion_pct", "p50_pct", "p95_pct")])
    print("adapter width cut cases median_delta(fusion,p50,p95) slower(p50,p95)")
    for key, rows in sorted(groups.items()):
        changes = np.array(rows)
        print(*key, len(rows), *np.median(changes, axis=0).round(2), *(changes[:,1:] > 0).sum(axis=0))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("output", type=Path, nargs="?")
    args = p.parse_args()
    if args.output is None:
        grouped(args.folder)
    else:
        report(args.folder, args.output)
