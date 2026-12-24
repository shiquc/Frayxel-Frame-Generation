"""Recompute the published totals using only the archived CSV files."""
from collections import defaultdict
import csv
from pathlib import Path
from statistics import median


def rows(name):
    path = Path(__file__).parent / "results" / (name + ".csv")
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def report():
    quality = rows("quality")
    assert len(quality) == 1280
    batches = defaultdict(lambda: [0, 0])
    for r in quality:
        key = tuple(r[k] for k in ("id", "card", "start", "rate"))
        for i, field in enumerate(("std_sse", "bal_sse")):
            batches[key][i] += int(r[field])
    assert len(batches) == 640
    print("Batches above +1%:", sum(b > 1.01*a for a, b in batches.values()))
    for metric in ("sse", "l1", "edge"):
        a, b = (sum(int(r[m + "_" + metric]) for r in quality) for m in ("std", "bal"))
        print(metric, f"{100*(b/a-1):+.5f}%")
    samples = defaultdict(list)
    for r in rows("steady"):
        samples[r["adapter"], r["id"], r["variant"]].append(float(r["total_ms"]))
    assert len(samples) == 40 and all(len(x) == 32 for x in samples.values())
    for card in ("1", "0"):
        gains = []
        for game in rows("sources"):
            a, b = (median(samples[card, game["id"], mode]) for mode in ("0", "2"))
            gains.append(100*(1-b/a))
        print(card, f"{median(gains):.2f}%")


if __name__ == "__main__":
    report()
