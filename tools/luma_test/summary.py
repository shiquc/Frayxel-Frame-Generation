"""Read the portable UTF-8 reports, retaining one row per run, adapter, suite and rate."""
import argparse
import csv
from collections import defaultdict
import hashlib
from math import isfinite
from pathlib import Path
import statistics
import sys

LITE = {"pan", "layers", "fine"}
REPLAY = {"clip"+str(i) for i in (17, 1, 19, 14, 2, 3, 7)}
CHECKS = {"base", "two", "perf", "hdr10", "scrgb", "pan-2-repeat", "pan-4-repeat"}


def quantile(seq, p):
    a = sorted(seq)
    k = (len(a)-1)*p
    i = int(k)
    return a[i]+(a[i+1]-a[i])*(k-i)


def parse(path):
    data = path.read_text(encoding="utf-8-sig").splitlines()
    header = data[0].split("\t")
    if header[:3] != ["FRAYXEL-LUMA", "1", "0.7.5"] or header[3] not in ("Lite", "Replay"):
        raise ValueError("Unexpected report format")
    _, _, _, edition, token, utc, build = header
    scenes = LITE | (REPLAY if edition == "Replay" else set())
    devices, times, rows = {}, {}, {}
    passed, parity = defaultdict(set), defaultdict(set)
    failures, end = [], None
    for line in data[1:]:
        parts = line.split("\t")
        kind = parts[0]
        key = tuple(parts[1:3])
        if end:
            raise ValueError("Data after END")
        if kind == "DEVICE":
            if key in devices or len(parts) != 6:
                raise ValueError("Duplicate or malformed adapter")
            devices[key] = parts[3:]
        elif kind in ("TIMES", "ROW"):
            name, n = parts[3:5]
            case = (*key, name, int(n))
            if name not in scenes or int(n) not in (2, 4) or key not in devices:
                raise ValueError(case)
            if kind == "TIMES":
                t = list(map(float, parts[5].split(",")))
                if case in times or len(t) != 40 or not all(0 < x < 1000 for x in t):
                    raise ValueError(case)
                a = [x for i, x in enumerate(t) if i % 4 in (1, 2)]
                b = [x for i, x in enumerate(t) if i % 4 in (0, 3)]
                times[case] = [quantile(x, p) for p in (.50, .95) for x in (a, b)]
            else:
                if case in rows or len(parts) != 18 or case not in times:
                    raise ValueError(case)
                stored = list(map(float, parts[5:9]))
                if not all(isfinite(x) and abs(x-y) < 0.000002 for x, y in zip(stored, times[case])):
                    raise ValueError(("Timing mismatch", case))
                scores = list(map(int, parts[9:16]))
                if min(scores) < 0 or (parts[-1] == parts[-2]) != (scores[-1] == 0):
                    raise ValueError(("Quality mismatch", case))
                rows[case] = times[case]+scores
        elif kind == "PASS":
            passed[key].add(parts[3])
        elif kind == "PARITY" and parts[4] == parts[5]:
            parity[key].add(parts[3])
        elif kind == "ERROR":
            failures.append(line)
        elif kind == "END":
            end = parts[1:]
    status = "INCOMPLETE" if not end else end[-1]
    if end and list(map(int, end[:3])) != [len(devices), len(rows), len(failures)]:
        raise ValueError("Inconsistent totals")
    if status == "OK" and (not devices or failures or len(times) != len(rows)
                           or len(rows) != len(devices)*len(scenes)*2):
        raise ValueError("Incomplete report marked OK")
    for msg in failures:
        print(token, msg, file=sys.stderr)
    if status != "OK":
        print(token, status, file=sys.stderr)
    for key, (pci, driver, gpu) in devices.items():
        good = passed[key] == CHECKS and parity[key] == {"perf", "hdr10", "scrgb"}
        if status == "OK" and not good:
            raise ValueError(("Missing compatibility checks", key))
        for suite, chosen in (("generated", LITE), ("recorded", REPLAY)):
            for n in (2, 4):
                group = [v for (api, card, name, rate), v in rows.items()
                         if (api, card) == key and name in chosen and rate == n]
                if not group:
                    continue

                def change(i):
                    a = sum(x[i] for x in group)
                    return round((sum(x[i+1] for x in group)/a-1)*100, 4) if a else ""

                def timing(i):
                    return round(statistics.median((x[i+1]/x[i]-1)*100 for x in group), 3)

                worst = max(((x[5]/x[4]-1)*100 for x in group if x[4]), default=None)
                yield [token, utc, edition, build, status, *key, pci, driver, gpu, suite, n, len(group),
                       timing(0), timing(2), change(4), change(6), change(8),
                       round(worst, 4) if worst is not None else "", "OK" if good else "CHECK"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    reports, table = {}, []
    for src in args.paths:
        for path in sorted(src.glob("Frayxel-Luma-*.txt")) if src.is_dir() else [src]:
            digest = hashlib.sha256(path.read_bytes()).digest()
            if digest in reports:
                continue
            reports[digest] = path
            table.extend(parse(path))
    if not reports:
        raise ValueError("No reports found")
    fields = ("run utc edition build status api adapter pci driver gpu suite n count p50_pct p95_pct "
              "sse_pct l1_pct edge_pct worst_sse_pct checks").split()
    if args.csv:
        with args.csv.open("x", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(fields)
            w.writerows(table)
    else:
        print(*fields)
        for row in table:
            print(*row)


if __name__ == "__main__":
    main()
