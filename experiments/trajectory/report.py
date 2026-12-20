"""Compare paired trajectory samples. Negative error or GPU time changes are better."""
import argparse
import csv
from pathlib import Path

import numpy as np


def read(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def pairs(rows, fields):
    groups = {}
    for row in rows:
        key = tuple(row[f] for f in fields.split())
        pair = groups.setdefault(key, {})
        name = row["method"]
        if name in pair:
            raise ValueError(f"Duplicate {name} for {key}")
        pair[name] = row
    if not groups or any(set(p) != {"base", "trial"} for p in groups.values()):
        raise ValueError("Missing paired samples")
    return [(p["base"], p["trial"]) for p in groups.values()]


def change(a, b):
    return f"{100*(b/a-1):+.4f}%"


def errors(name, data, fields):
    print(name, len(data), "pairs (lower / higher / unchanged)")
    for field in fields.split():
        a, b = np.array([[int(row[field]) for row in pair] for pair in data]).T
        print(field, change(a.sum(), b.sum()), sum(a>b), sum(a<b), sum(a==b))


def report(folder, suffix):
    print("\nAdapter, fast", suffix)

    def rows(name):
        return read(folder / f"{name}-{suffix}.csv")

    games = pairs(rows("games"), "group case width n")
    for group in ("clips", "sequence"):
        errors(group, [p for p in games if p[0]["group"] == group], "sse extra missing temporal")
    errors("objects", pairs(rows("objects"), "seed camera speed"), "wide thin exposed common")
    hand = pairs([dict(row, method=m) for m in ("base", "trial") for row in rows("hand-"+m)],
                 "adapter fast width seed axis step shift blur")
    for field in ("iou", "digits_mae", "palm_mae"):
        a, b = np.mean([[float(row[field]) for row in pair] for pair in hand], axis=0)
        print(field, f"{a:.7f} -> {b:.7f}")

    timings(folder / f"timing-{suffix}.csv")
    repeat = folder / "repeat" / f"timing-{suffix}.csv"
    if repeat.exists():
        timings(repeat)


def timings(path):
    by_case = {}
    for pair in pairs(read(path), "case width n round"):
        key = tuple(pair[0][k] for k in ("case", "width", "n"))
        by_case.setdefault(key, []).append([float(r["flow"])+float(r["fusion"]) for r in pair])
    print(path.parent.name, "GPU ms, P50 then P95")
    changes = []
    for key, times in by_case.items():
        if len(times) != 24 or not np.all(np.isfinite(times)) or np.min(times) <= 0:
            raise ValueError(f"Invalid timings for {key}")
        stats = np.percentile(times, [50, 95], axis=0)
        changes.append(stats[:, 1]/stats[:, 0] - 1)
        print(*key, *(f"{a:.3f} -> {b:.3f} ({change(a,b)})" for a, b in stats))
    print("Median change", *(f"{v:+.2%}" for v in np.median(changes, axis=0)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    for path in sorted(args.folder.glob("games-*.csv")):
        report(args.folder, path.stem.removeprefix("games-"))
