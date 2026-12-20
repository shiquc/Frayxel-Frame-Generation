"""Summaries of single-pair errors, two-batch continuity and GPU execution time."""
import argparse
from pathlib import Path

import numpy as np

from experiments.direction.report import read, summarize

COLUMNS = "sse extra missing temporal flip spike".split()


def continuity(rows):
    results = {}
    for row in rows:
        mode = int(row["mode"])
        key = row["case"], row["frame"], row["n"]
        group = results.setdefault(mode, {})
        if key in group:
            raise ValueError("Duplicate boundary")
        group[key] = tuple(int(row[k]) for k in ("cells", "flip", "speed"))
    baseline = {k: v[0] for k, v in results[0].items()}
    for mode, group in results.items():
        if {k: v[0] for k, v in group.items()} != baseline:
            raise ValueError("Different boundary masks")
        yield mode, *np.sum(list(group.values()), axis=0)


def timing(rows):
    for adapter, width in sorted({(r["adapter"], r["width"]) for r in rows}):
        group = [r for r in rows if r["adapter"] == adapter and r["width"] == width]
        modes = sorted({int(r["mode"]) for r in group})
        keys = {(r["case"], r["round"]) for r in group}
        for mode in modes:
            g = [r for r in group if int(r["mode"]) == mode]
            if len(g) != len(keys) or {(r["case"], r["round"]) for r in g} != keys:
                raise ValueError("Unmatched timings")
            p50, p95 = np.percentile([float(r["total_ms"]) for r in g], [50, 95])
            if mode == 0:
                base = p50
            yield adapter, width, mode, round(p50, 5), round(p95, 5), round(100*(p50/base-1), 2)


def shared_report(path):
    print("shared frame")
    for index in (1, 0):
        print("adapter", index, "mode cells flips jumps")
        boundaries = read(path, f"boundaries-{index}")
        for tag in ("all", "gow", "spider", "skyrim"):
            for row in continuity([r for r in boundaries if tag in ("all", r["case"])]):
                print(tag, *row)
        print("windows")
        summarize(read(path, f"windows-{index}"), COLUMNS[:4])
        stream = read(path, f"stream-{index}")
        for kind in ("clip", "move", "stop", "reverse"):
            print(kind)
            summarize([r for r in stream if r["case"].split("/")[1] == kind], COLUMNS[:4])
    print("adapter width mode p50 p95 delta%")
    for row in timing(read(path, "timing")):
        print(*row)


def report(folder):
    for name in ("full", "compact", "guard", "support"):
        path = folder / name
        print(name)
        screen = read(path, "screen")
        summarize(screen, COLUMNS)
        if name == "full":
            continue
        check = read(path, "check")
        print("screen + check")
        summarize(screen+check, COLUMNS)
        for group in ("check", "radeon", "high", "rates", "sequence", "geometry"):
            if not (path / (group+".csv")).exists():
                continue
            rows = read(path, group)
            if group == "geometry":
                print(group)
                summarize(rows, "yaw object body fingers total".split())
            else:
                for kind in sorted({r["kind"] for r in rows}):
                    print(group, kind)
                    summarize([r for r in rows if r["kind"] == kind], COLUMNS)
        for index in (1, 0):
            print("adapter", index, "mode cells flips jumps")
            for row in continuity(read(path, f"boundaries-{index}")):
                print(*row)
        print("adapter width mode p50 p95 delta%")
        for row in timing(read(path, "timing")):
            print(*row)
    if (folder / "shared").is_dir():
        shared_report(folder / "shared")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    report(p.parse_args().folder)
