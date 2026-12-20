"""Pool raw errors by metric, not by percentages of individual frames."""
import argparse
import csv
from pathlib import Path

import numpy as np


def read(folder, name):
    with (folder / (name + ".csv")).open(newline="") as f:
        return list(csv.DictReader(f))


def summarize(rows):
    groups = {}
    for r in rows:
        mode = int(r["mode"])
        key = (r["case"], r["n"], r.get("index"), r.get("width"))
        group = groups.setdefault(mode, {})
        if key in group or mode == 20:
            raise ValueError("Duplicate case or disabled probe differs from the SDK")
        group[key] = r
    ref = groups.pop(0)
    for mode, group in groups.items():
        if group.keys() != ref.keys():
            raise ValueError("Mismatched cases")
        def totals(data):
            values = np.array([[int(data[key][metric]) for metric in
                                ("sse", "extra", "missing", "enter", "inner", "exit")]
                               for key in ref], dtype=np.int64)
            return np.column_stack((values, values[:, 3:].sum(axis=1)))
        base, new = totals(ref), totals(group)
        delta = 100 * (new.sum(axis=0) - base.sum(axis=0)) / np.maximum(1, base.sum(axis=0))
        d = new[:, -1] - base[:, -1]
        print(mode, len(d), *delta.round(4), int((d < 0).sum()), int((d > 0).sum()))


def main(folder):
    print("mode n sse extra missing enter inner exit total_temporal improved worse")
    for name in ("screen", "check", "radeon", "high"):
        print(name)
        summarize(read(folder, name))
    sequence = read(folder, "sequence")
    for tag in ("clip", "move", "reverse", "stop", "gow/50", "spider/24", "skyrim/288"):
        print(tag)
        rows = [r for r in sequence if tag in (r["kind"], r["case"])]
        summarize(rows)
        if tag in ("move", "reverse"):
            for mode in sorted({r["mode"] for r in rows}):
                group = [r for r in rows if r["mode"] == mode]
                def total(k):
                    return sum(int(r[k]) for r in group)
                print("geometry", mode, *[round(100 * total(k+"_bad") / total(k), 4)
                                         for k in ("center", "side")], "changed", total("changed"))
    print("adapter width mode total_p50 total_p95 flow_p50")
    times = read(folder, "timing")
    for adapter in ("1", "0"):
        for width in ("1920", "2560"):
            for mode in ("0", "20", "31", "33"):
                g = [r for r in times if (r["adapter"], r["width"], r["mode"]) == (adapter, width, mode)]
                print(adapter, width, mode, *np.percentile([float(r["total_ms"]) for r in g], [50, 95]).round(4),
                      round(np.median([float(r["flow_ms"]) for r in g]), 4))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    main(p.parse_args().folder)
