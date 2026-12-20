"""Summarize the saved D3D11 diagnostics without access to the game recordings."""
import argparse
import csv
from pathlib import Path

import numpy as np

from experiments.flow18.report import timings
from experiments.occlusion.report import read_scores, summary


def read(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def methods(rows):
    return list(dict.fromkeys(r["method"] for r in rows))


def geometry(rows, width):
    height = width * 9 // 16 // 4
    body = (height - height//3) * (width//9)
    tips = (height//3) * sum(x % 34 < 14 for x in range(width//9))
    print("method side_error_% yaw_delta_dB body_rmse tips_rmse")
    for method in methods(rows):
        subset = [r for r in rows if r["method"] == method and abs(int(r["angle"])) >= 5]
        if len({(r["seed"], r["angle"]) for r in subset}) != 9 or len(subset) != 9:
            raise ValueError("Expected nine fast rotations")
        side, wrong, yaw, obj, fingers = (sum(int(r[k]) for r in subset)
                                          for k in ("side", "side_bad", "yaw", "body", "fingers"))
        if method == "base":
            ref = yaw
        channels = len(subset) * 2 * 3
        print(method, np.round([100*wrong/side, 10*np.log10(ref/yaw),
                                np.sqrt(obj/(channels*body)), np.sqrt(fingers/(channels*tips))], 3))


def outcomes(rows):
    keys, data = read_scores(rows)
    for n in (None, 3):
        cases = [k for k in keys if n is None or k[2] == n]
        for name, scores in data.items():
            values = np.stack([sum(scores[(*k, i)] for i in range(1, k[2]+1)) for k in cases])
            if name == "base":
                ref = values
                continue
            delta = values[:, 0] - ref[:, 0]
            print(name, n or "all", "SSE better/worse/same", (delta < 0).sum(),
                  (delta > 0).sum(), (delta == 0).sum())
            print("delta %", np.round(100 * (values.sum(0)/ref.sum(0) - 1), 5))


def timing(rows):
    for kind in ("all", "rapid"):
        for method in methods(rows):
            ms = [float(r["flow_ms"]) + float(r["fusion_ms"]) for r in rows
                  if r["method"] == method and r["fast"] == "0" and (kind == "all" or r["case"] == kind)]
            print(kind, method, len(ms), "p50/p95 ms", np.round(np.percentile(ms, [50, 95]), 4))


def tracks(rows):
    print("width point method mean_mae minimum_correlation dx_by_step")
    for width in ("1920", "2560"):
        for point in ("head", "shoulder", "hand", "pillar", "floor"):
            for name in ("base", "local", "parent"):
                data = [r for r in rows if (r["width"], r["point"], r["method"]) == (width, point, name)]
                if [r["step"] for r in data] != ["1", "2", "3"]:
                    raise ValueError("Expected three horizontal displacements")
                print(width, point, name, round(np.mean([float(r["mae"]) for r in data[:2]]), 3),
                      round(min(float(r[k]) for r in data for k in ("ref_corr", "corr")), 3),
                      np.round([float(r["dx"]) for r in data], 2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path, default=Path(__file__).with_name("results"))
    for path in sorted(p.parse_args().folder.glob("*.csv")):
        kind = path.stem.split("-")[0]
        print(path.name)
        rows = read(path)
        if kind in ("recorded", "full"):
            outcomes(rows)
            summary(rows)
        elif kind == "geometry":
            geometry(rows, int(path.stem.split("-")[1]))
        elif kind == "time":
            timing(rows)
        elif kind == "timing":
            for record in timings(path):
                print(*record)
        elif kind == "track":
            tracks(rows)
        elif kind in ("rapid", "standard"):
            for method in methods(rows):
                data = [r for r in rows if r["method"] == method]
                edge = sum(int(r["edge"]) for r in data)
                if method == "base":
                    ref = edge
                print(method, "edge delta %", round(100*(edge/ref-1), 3),
                      "hold", sum(int(r["hold"]) for r in data))
        elif kind == "motion":
            for r in rows:
                if r["level"] == "0":
                    print(r["width"], r["point"], r["method"], "far_right/cells",
                          r["far_right"], r["cells"], "median_x", r["median_x"])
