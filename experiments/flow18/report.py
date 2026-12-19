"""Summarize paired dev18 test results. Compare the same frame windows only."""
import argparse
import csv
from collections import Counter, defaultdict
from math import log10
from pathlib import Path

import numpy as np


def records(paths):
    groups = defaultdict(lambda: defaultdict(Counter))
    steps = set()
    for path in paths:
        with path.open(newline="") as stream:
            for row in csv.DictReader(stream):
                key = row["case"], int(row["width"]), int(row["n"])
                method, step = row["method"], int(row["step"])
                if key[2] not in (2, 3, 4) or not 1 <= step <= key[2]:
                    raise ValueError(f"Invalid step {step} for {key}")
                kind = "enter" if step == 1 else "exit" if step == key[2] else "inner"
                if row["kind"] != kind:
                    raise ValueError(f"Invalid step kind for {key} at {step}")
                if (key, method, step) in steps:
                    raise ValueError(f"Overlapping batch {key} in {path}")
                steps.add((key, method, step))
                item = groups[method][key]
                for field in ("sse", "edge", "pixels", "extra", "missing", "repeat", "cut"):
                    item[field] += int(row[field])
                item[kind] += int(row["edge"])
    if not groups.get("base"):
        raise ValueError("Missing baseline")
    for method, cases in groups.items():
        if cases.keys() != groups["base"].keys():
            raise ValueError(f"Unpaired cases for {method}")
        for key in cases:
            if any((key, method, i) not in steps for i in range(1, key[2]+1)):
                raise ValueError(f"Incomplete batch {method} {key}")
            if cases[key]["pixels"] != groups["base"][key]["pixels"]:
                raise ValueError(f"Different reference masks for {method} {key}")
    return groups


def change(old, new):
    return f"{100*(new/old-1):+.3f}%" if old else "n/a"


def summarize(groups):
    base = groups["base"]
    for subset in [None, *sorted({key[1:] for key in base})]:
        keys = [k for k in base if subset is None or k[1:] == subset]
        for method, cases in groups.items():
            if method == "base":
                continue
            old, new = (sum((group[k] for k in keys), Counter()) for group in (base, cases))
            better = sum(cases[k]["sse"] < base[k]["sse"] for k in keys)
            worse = sum(cases[k]["sse"] > base[k]["sse"] for k in keys)
            psnr = 10 * log10(old["sse"]/new["sse"]) if old["sse"] and new["sse"] else None
            yield [subset or "all", method, better, worse, len(keys)-better-worse,
                   f"{psnr:+.4f}" if psnr is not None else "n/a",
                   *(change(old[k], new[k]) for k in ("edge", "enter", "inner", "exit", "extra", "missing")),
                   new["repeat"], new["cut"]]


def timings(path):
    groups = defaultdict(list)
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            key = int(row["width"]), int(row["n"]), row["method"]
            groups[key].append(float(row["flow"]) + float(row["fusion"]))
    for key, values in sorted(groups.items()):
        yield [*key, len(values), *np.percentile(values, [50, 95]).round(4)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--timing", action="store_true")
    args = parser.parse_args()
    if args.timing:
        print("width multiplier method count p50 p95")
        rows = timings(args.path)
    else:
        print("set method better worse equal dB edge enter inner exit extra missing repeats cut_steps")
        rows = summarize(records([args.path]))
    for r in rows:
        print(*r)
