"""Check the archive and recompute the summary without running archived code."""
import csv
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
GROUPS = {"arc091": 12, "history091": 8, "kalman091": 9, "phase091": 24, "micro091": 69}


def check(ok, name):
    if not ok:
        raise ValueError(name)


def contents(raw):
    result = {}
    with ZipFile(BytesIO(raw)) as z:
        for entry in z.infolist():
            name = entry.filename
            p = PurePosixPath(name)
            check(not p.is_absolute() and ".." not in p.parts and p.as_posix() == name
                  and ":" not in name and "\\" not in name and name not in result, name)
            result[name] = z.read(entry)
    return result


def table(raw):
    return list(csv.DictReader(StringIO(raw.decode("utf-8-sig"))))


def load():
    raw = (HERE / "records.zip").read_bytes()
    check(sha256(raw).hexdigest() == (HERE / "records.zip.sha256").read_text().split()[0], "ZIP")
    files = contents(raw)
    index = table((HERE / "index.csv").read_bytes())
    check(list(files) == [row["file"] for row in index], "index")
    check(set(name.split("/")[0] for name in files) == GROUPS.keys(), "groups")
    for r in index:
        data = files[r["file"]]
        check(len(data) == int(r["bytes"]) and sha256(data).hexdigest() == r["sha256"], r["file"])
    groups = {}
    for name, size in GROUPS.items():
        key = name + "/records.zip"
        data = contents(files[key])
        check(len(data) == size and all(p.endswith(".csv") for p in data), key)
        groups[name] = data
    return groups


def total(rows, mode, field, **filters):
    values = [float(r[field]) for r in rows if r["mode"] == str(mode)
              and all(r[k] == str(v) for k, v in filters.items())]
    check(values, (mode, field, filters))
    return sum(values)


def change(rows, mode, field, **filters):
    return 100 * (total(rows, mode, field, **filters) / total(rows, 0, field, **filters) - 1)


def verify():
    groups = load()
    arc = table(groups["arc091"]["wide/tracks.csv"])
    history = table(groups["history091"]["isolate.csv"])
    kalman = table(groups["kalman091"]["real.csv"])
    phase = table(groups["phase091"]["stream6/tails.csv"])
    ai = groups["micro091"]
    print("Arc 6x deformation %+0.2f%%" % change(arc, 5, "distortion", n=6))
    print("Current only / history SSE", *(f"{change(history, m, 'sse', kind='pan'):+.2f}%"
                                          for m in (1, 2)))
    print("Adaptive filter SSE %+.3f%%" % change(kalman, 2, "sse"))
    print("Phase 6x jumps above 3 px", *(int(total(phase, m, "over3", location="all"))
                                         for m in (0, 13)))
    for device in ("nv", "amd"):
        tracks = table(ai[f"final_{device}/tracks.csv"])
        check(len(tracks) == 30 * 5 * 8, device)
        print(device, "163-param deformation %+.2f%%" % change(tracks, 28, "distortion"))
    for key, n in (("stream_sub", 6), ("reference_final", 2)):
        rows = table(ai[key + ".csv"])
        print(key, "fixed / linear / network", *(f"{change(rows, m, 'relative', n=n):+.2f}%"
                                                  for m in (71, 73, 74)))
    lines = table(ai["lines_final.csv"])
    check(total(lines, 0, "shared") == len(table(ai["segments.csv"])) == 4232, "line count")
    print("Bend above 0.5 px, base / fixed / linear / network",
          *(int(total(lines, m, "overhalf")) for m in (0, 71, 73, 74)))
    parity = table(ai["parity.csv"])
    check(len(parity) == 180 and all(int(r["different"]) == 0 for r in parity), "RGBA parity")
    print("OK", len(groups), "experiments,", sum(map(len, groups.values())), "CSV files")


if __name__ == "__main__":
    verify()
