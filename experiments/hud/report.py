"""Summarize one quality, game or timing CSV produced by the HUD tests."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

import numpy as np


def quality(rows):
    groups = defaultdict(lambda: np.zeros(4))
    for row in rows:
        groups[row["area"], row["method"]] += [
            int(row[k]) for k in ("pixels", "abs_rgb", "bad32", "changed")]
    print("area method pixels MAE bad32_percent changed_pixels")
    for (tag, name), (n, err, bad, changed) in sorted(groups.items()):
        print(tag, name, int(n), round(err/(3*n), 3), round(100*bad/n, 3), int(changed))


def game(rows):
    groups = defaultdict(lambda: defaultdict(lambda: np.zeros(6)))
    for row in rows:
        key = row["case"], row["width"], row["n"]
        groups[row["method"]][key] += [
            int(row[k]) for k in ("changed", "better", "worse", "base_abs", "new_abs", "severe")]
    print("method improved equal regressed changed better worse base_abs new_abs severe")
    for name, cases in groups.items():
        values = np.array(list(cases.values()))
        delta = values[:, 4] - values[:, 3]
        print(name, sum(delta < 0), sum(delta == 0), sum(delta > 0), *values.sum(axis=0).astype(int))


def timing(rows):
    groups = defaultdict(lambda: defaultdict(dict))
    for row in rows:
        key = row["case"], row["n"], row["round"]
        total = float(row["flow"]) + float(row["fusion"])
        for tag in ("all", row["n"]):
            samples = groups[tag][row["method"]]
            if key in samples:
                raise ValueError(f"Duplicate round {key}")
            samples[key] = total
    print("multiplier method samples p50_ms p95_ms p50_change_percent p95_change_percent")
    for tag, methods in groups.items():
        base = methods["base"]
        ref = np.percentile(list(base.values()), [50, 95])
        for name, samples in methods.items():
            if samples.keys() != base.keys():
                raise ValueError(f"Unpaired times for {name}")
            stats = np.percentile(list(samples.values()), [50, 95])
            print(tag, name, len(samples), *stats.round(4), *(100*(stats/ref-1)).round(2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+")
    for path in parser.parse_args().paths:
        with path.open(newline="") as stream:
            print(path.name)
            data = csv.DictReader(stream)
            if "area" in data.fieldnames:
                quality(data)
            elif "severe" in data.fieldnames:
                game(data)
            else:
                timing(data)
