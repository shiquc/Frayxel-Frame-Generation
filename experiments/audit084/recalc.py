"""Read existing measurements and print the review's paired comparisons.
Run from the Frayxel repository root. No GPU or video access.
"""
import csv
from collections import defaultdict
from pathlib import Path
import numpy as np

TEMP = Path("../.test-tmp")


def read(path):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def groups(rows, cols):
    result = defaultdict(list)
    for r in rows:
        result[tuple(r[k] for k in cols.split())].append(r)
    return result


def phases():
    # Reference median displacement projected onto the chord from A to B.
    p = read(Path("experiments/phase_trace/results/points.csv"))
    v = groups([r for r in p if r["method"] == "base" and r["side"] == "a"],
               "clip center group")
    t = np.array([.25, .5, .75])
    w = t * (1 - t)
    errors = []
    counts = []
    bounds = []
    print("clip center group count | progress % | best possible worst error (pp)")
    for key, sample in v.items():
        sample.sort(key=lambda x: int(x["slot"]))
        assert [x["slot"] for x in sample] == ["1", "2", "3"]
        filename = "points_" + "_".join(key) + ".csv"
        raw = read(TEMP / "frayxel-phase084/checked1" / filename)
        tracks = groups([x for x in raw if x["method"] == "base" and x["side"] == "a"], "slot")
        parts = [sorted(tracks[(str(i),)], key=lambda x: int(x["point"])) for i in (1, 2, 3)]
        count = int(sample[0]["count"])
        assert all([int(x["point"]) for x in part] == list(range(count)) for part in parts)
        counts.append(count)
        m = np.array([[[float(x[k]) for k in "ax ay bx by x y".split()] for x in part] for part in parts])
        d = m[:, :, 2:4] - m[:, :, :2]
        obs = m[:, :, 4:] - m[:, :, :2]
        projection = (obs * d).sum(axis=-1) / (d * d).sum(axis=-1)
        med = np.median(projection, axis=1)
        assert max(abs(med - [float(x["progress"]) for x in sample])) < .0001
        e = med - t
        # Minimize max_i |e_i - k*w_i| over all real k. The feasible intervals
        # [(e_i-E)/w_i, (e_i+E)/w_i] must have a common intersection.
        bound = max(abs(w[i] * e[j] - w[j] * e[i]) / (w[i] + w[j])
                    for i in range(3) for j in range(i))
        bounds.append(bound)
        print(*key, count, (med * 100).round(3), round(bound * 100, 3))
        fitted = t + w * np.dot(e, w) / np.dot(w, w)
        def distance(x):
            return np.median(np.linalg.norm(obs - x.reshape(3, -1, 1) * d, axis=-1), axis=1)
        errors.append([distance(x) for x in (t, fitted, med, projection)])
    assert len(v) == 22 and sum(counts) == 1715
    print("Batches with unavoidable error >5 pp", sum(z > .05 for z in bounds), "/", len(bounds))
    print("P50 across output times of median track error, px (linear, fitted, median, per point)")
    print(np.median(np.hstack(errors), axis=1).round(3))


def stages():
    for card in "10":
        v = read(TEMP / f"frayxel-phase084/checked{card}/stage.csv")
        batches = groups([r for r in v if r["method"] == "base"], "clip center group slot")
        assert len(batches) == 66 and all(len(g) == 6 for g in batches.values())
        data = [{r["kind"]: int(r["sse"]) for r in g} for g in batches.values()]
        for i, j in [("raw_warp", "repaired"), ("repaired", "biased"), ("biased", "final")]:
            a, b = (np.array([x[tag] for x in data], dtype=np.float64) for tag in (i, j))
            print(card, i, j, "SSE %", round(100 * (b.sum()/a.sum() - 1), 4),
                  "wins/losses", sum(b < a), sum(b > a))


def texture():
    def key(r):
        return tuple(r[k] for k in "clip window start n slot card".split())
    old = read(TEMP / "frayxel-expand085/frames.csv")
    ref = {key(r): int(r["sse"]) for r in old if r["method"] == "base"}
    outer = TEMP / "frayxel-local085/outer"
    rows = [r for d in (outer, outer / "card1", outer / "card0")
            for r in read(d / "main/measures.csv")]
    assert len(ref) == len(rows) == 6880 and set(ref) == {key(r) for r in rows}
    for r in rows:
        assert r["method"] == "outer"
        r["delta"] = int(r["sse"]) - ref[key(r)]
    large = []
    for card in "10":
        v = [r for r in rows if r["card"] == card]
        batch = groups([r for r in v if r["n"] == "4"], "clip window start")
        assert len(v) == 3440 and len(batch) == 688 and all(len(g) == 3 for g in batch.values())
        win = [g for g in batch.values() if sum(r["delta"] for r in g) < 0]
        mixed = [g for g in win if any(r["delta"] > 0 for r in g)]
        bad = lambda r: 100 * r["delta"] > ref[key(r)]
        large.append({key(r)[:-1] for r in v if bad(r)})
        print(card, "outer SSE %", round(100*sum(r["delta"] for r in v)/sum(ref[key(r)] for r in v), 6),
              "losses >1%", len(large[-1]), "4x wins", len(win), "wins with a loss", len(mixed),
              "wins with a loss >1%", sum(any(bad(r) for r in g) for g in mixed))
        # Pair 2x midpoints with 4x side frames depicting the same reference instant.
        def target(r):
            return r["clip"], r["window"], int(r["start"]) + int(r["slot"])
        paired = [{target(r): ref[key(r)] for r in v if r["n"] == n and r["slot"] != "2"} for n in "24"]
        short, long = paired
        assert len(short) == 1376 and short.keys() == long.keys()
        print(card, "short/long group size", len(short), "short wins", sum(short[k] < long[k] for k in short),
              "baseline long/short total SSE", round(sum(long.values())/sum(short.values()), 5))
    print("Matched losses >1% on both cards", len(large[0] & large[1]))


def times():
    reference = read(Path("docs/benchmarks/hud084/timing.csv"))
    print("card variant rate | P50 flow / fusion / total ms | total P95 ms | P50 fusion share %")
    for card in "10":
        rows = [r for c in ("17", "3", "7")
                for r in read(TEMP / f"frayxel-check084/d11-{card}-{c}-sdk.csv")]
        for (m, n), v in sorted(groups(rows, "variant multiplier").items()):
            tab = next(r for r in reference if (r["card"], r["variant"], r["n"]) == (card, m, n))
            data = np.array([[float(r[k]) for k in ("flow_ms", "fusion_ms", "total_ms")] for r in v])
            assert len(v) == 72
            assert abs(float(tab["sdk_p50_ms"]) - np.median(data[:, 2])) < .00001
            p95 = np.percentile(data[:, 2], 95)
            assert abs(float(tab["sdk_p95_ms"]) - p95) < .00001
            print(card, m, n, np.median(data, axis=0).round(3), round(p95, 3),
                  round(np.median(data[:, 1] / data[:, 2]) * 100, 1))


if __name__ == "__main__":
    phases()
    stages()
    texture()
    times()
