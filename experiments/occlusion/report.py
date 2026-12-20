"""Aggregate paired CSVs. Keep missed edges distinct from spurious edges."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

import numpy as np


def read_scores(rows):
    scores = defaultdict(dict)
    for r in rows:
        name = r["method"]
        key = (r["case"], int(r["width"]), int(r["n"]), int(r["step"]))
        if key in scores[name]:
            raise ValueError(f"Duplicate step {key}")
        scores[name][key] = np.array([int(r[k]) for k in ("sse", "extra", "missing", "temporal")])
    base = scores.pop("base")
    cases = sorted({k[:3] for k in base})
    expected = [(*k, i) for k in cases for i in range(1, k[2]+1)]
    if not cases or set(base) != set(expected) or not scores:
        raise ValueError("Incomplete baseline or missing trials")
    for method, data in scores.items():
        if data.keys() != base.keys():
            raise ValueError(f"Unpaired results for {method}")
    return cases, {"base": base, **scores}


def summary(rows):
    cases, scores = read_scores(rows)
    groups = defaultdict(list)
    for k in cases:
        for group in ("all", f"{k[1]}-{k[2]}x", k[0].split("/")[0]):
            groups[group].append(k)
    print("method subset batches change_percent[sse extra missing temporal] improved_batches")
    for group, keys in groups.items():
        for method, data in scores.items():
            batch = np.stack([sum(data[(*k, step)] for step in range(1, k[2]+1)) for k in keys])
            if method == "base":
                ref = batch
                continue
            denom = ref.sum(axis=0)
            delta = 100 * (batch.sum(axis=0) - denom) / np.where(denom, denom, np.nan)
            print(method, group, len(keys), delta.round(3), (batch < ref).sum(axis=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    with parser.parse_args().path.open(newline="") as f:
        summary(csv.DictReader(f))
