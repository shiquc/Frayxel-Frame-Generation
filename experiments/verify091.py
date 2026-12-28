"""Verify the boundary and Android archives using Python's standard library only."""
import csv
import hashlib
import io
from pathlib import Path
from statistics import median
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent


def check(ok, label):
    if not ok:
        raise ValueError(label)


def rows(data, header=True):
    reader = csv.DictReader if header else csv.reader
    return list(reader(io.StringIO(data.decode("utf-8-sig"))))


def load(topic):
    path = ROOT / topic
    digest = (path / "records.zip.sha256").read_text().split()[0]
    data = (path / "records.zip").read_bytes()
    check(hashlib.sha256(data).hexdigest() == digest, topic)
    result = {}
    with ZipFile(io.BytesIO(data)) as z:
        index = rows((path / "index.csv").read_bytes())
        check(z.namelist() == [r["file"] for r in index], "index mismatch")
        for r in index:
            key = r["file"]
            raw = z.read(key)
            check(key not in result and len(raw) == int(r["bytes"]), key)
            check(hashlib.sha256(raw).hexdigest() == r["sha256"], key)
            result[key] = raw
    print(topic, len(result), "files verified")
    return result


def check_window(library, clip, digest, start, length):
    row = library[clip]
    check(row["sha256"] == digest and 0 <= start < start+length < int(row["frames"]), clip)
    spans = [map(int, entry.split("+")) for entry in row["other_start+n"].split()]
    check(any(i <= start and i+n >= start+length for i, n in spans), (clip, start))


def boundary(data, library):
    inputs = rows(data["inputs.csv"])
    check(len(inputs) == 48, "boundary windows")
    for r in inputs:
        check_window(library, r["id"], r["sha256"], int(r["start"]), 12)
    frames = {}
    for r in rows(data["metrics.csv"]):
        key = (r["n"], r["clip"], r["win"], r["start"], r["k"], r["mode"])
        check(key not in frames, key)
        frames[key] = int(r["sse"])
    check(len(frames) == 4200, "boundary measurements")
    totals = rows(data["totals.csv"])
    check(len(totals) == 9, "boundary results")
    for r in totals:
        samples = [(frames[k[:-1]+("base",)], s) for k, s in frames.items()
                   if (k[0], k[-1]) == (r["n"], r["mode"])]
        delta = 100*(sum(b for a, b in samples)/sum(a for a, b in samples)-1)
        better = sum(200*b < 199*a for a, b in samples)
        worse = sum(200*b > 201*a for a, b in samples)
        check(abs(delta-float(r["sse_pct"])) < .000001, r)
        check([better, worse, len(samples)-better-worse] ==
              [int(r[k]) for k in ("better", "worse", "rest")], r)
        if r["mode"] == "gt":
            print(r["n"]+"x geometry + time: SSE %+.6f%%" % delta, better, worse)


def android(data, library):
    for clip, digest, x, y in rows(data["mobile-tiers091/inputs.csv"], False):
        for start in (x, y):
            check_window(library, clip, digest, int(start), 32)
    phone = "normal-path091/phone/"
    for line in data[phone+"inputs.txt"].decode().splitlines():
        v = line.split()
        check_window(library, v[0], v[-1], int(v[-2]), 16)
    for key, count in [("mali091c/verify.csv", 3600), (phone+"parity.csv", 270),
                       ("app-sdk/logs/phone-parity.csv", 270)]:
        qa = rows(data[key], False)
        check(len(qa) == len({tuple(r[:5]) for r in qa}) == count, key)
        check(all(r[-3:] == ["0"]*3 for r in qa), key)
    pc = rows(data["app-sdk/logs/parity.csv"])
    check(len(pc) == 135 and all(r["android_sha256"] == r["windows_sha256"] for r in pc), "T600")
    check(data[phone+"delivery/queue.log"].count(b"20/20 identical") == 2, "async")
    tiers = rows(data["mobile-tiers091/quality.csv"])
    check(len(tiers) == 288, "tier sample count")
    def total(key):
        return sum(int(r[key]) for r in tiers)
    diff = (total("bal_sse")/total("std_sse")-1)*100
    check(round(diff, 6) == .001038, "balanced vs standard")
    print("Balanced vs standard: SSE %+.6f%%" % diff)
    timing = rows(data["mali091c/final.csv"], False)
    for r in rows(data["mali091c/final-summary.csv"]):
        samples = [x for x in timing if x[0].endswith("-"+r["height"]+".raw")
                   and x[1:3] == [r["tier"], r["mult"]]]
        for side, field in enumerate(("oldTotal", "newTotal")):
            values = [float(x[8]) for x in samples if int(x[5]) == side]
            check(len(values) == int(r["pairs"]), field)
            check(abs(median(values)-float(r[field])) < .000051, field)
    paired = {}
    for order in ("ab", "ba"):
        for r in rows(data[phone+"paced-"+order+".csv"], False):
            key = (order, int(r[1]), int(r[0]))
            side = int(r[3]) ^ int(order == "ba")
            entry = paired.setdefault(key, {})
            check(side not in entry, key)
            entry[side] = list(map(float, r[4:]))
    check(len(paired) == 1536 and all(v[0][5] == v[1][5] for v in paired.values()), "paced pairs")
    for r in rows(data[phone+"paced.csv"]):
        if r["case"] != "both" or r["metric"] not in ("cpu", "gpu", "sync"):
            continue
        for side, field in enumerate(("baseMedian", "candidateMedian")):
            values = [v[side] for k, v in paired.items() if "batch"+str(k[1]) == r["path"]]
            xs = [{"cpu": a+b, "gpu": c+d, "sync": e}[r["metric"]] for a,b,c,d,e,_ in values]
            check(len(xs) == 512 and abs(median(xs)-float(r[field])) < .000001, r)
        print(r["path"], r["metric"], r["baseMedian"], "->", r["candidateMedian"], "ms")


if __name__ == "__main__":
    library = {r["id"]: r for r in rows((ROOT/"game_library/tested.csv").read_bytes())}
    boundary(load("boundary091"), library)
    android(load("android/v0.9.1"), library)
