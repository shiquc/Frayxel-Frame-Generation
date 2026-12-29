"""Offline checks for the ten v0.9.1 research topics. Standard library only."""
import csv
import hashlib
import io
from pathlib import Path, PurePosixPath
from statistics import median
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


def check(condition, label):
    if not condition:
        raise ValueError(label)


def table(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def read_archive(data):
    with ZipFile(io.BytesIO(data)) as archive:
        result = {}
        for name in archive.namelist():
            path = PurePosixPath(name)
            check(not path.is_absolute() and ".." not in path.parts and "\\" not in name
                  and ":" not in name and name not in result, name)
            result[name] = archive.read(name)  # Includes CRC validation.
    return result


def load():
    raw = (HERE / "records.zip").read_bytes()
    expected = (HERE / "records.zip.sha256").read_text().split()[0]
    check(hashlib.sha256(raw).hexdigest() == expected, "archive checksum")
    files = read_archive(raw)
    index = table((HERE / "index.csv").read_bytes())
    check(list(files) == [r["file"] for r in index], "file list")
    data = {}
    for row in index:
        name = row["file"]
        raw = files[name]
        check(len(raw) == int(row["bytes"]) and
              hashlib.sha256(raw).hexdigest() == row["sha256"], name)
        if name.endswith("/records.zip"):
            data[name.rsplit("/", 1)[0]] = read_archive(raw)
    check(len(data) == 11 and sum(map(len, data.values())) == 176, "nested records")
    print(len(files), "files,", len(data), "data archives verified")
    return files, data


def coverage(files, data):
    library = {r["id"]: r for r in table((HERE.parent / "game_library/tested.csv").read_bytes())}
    windows = table(files["fourway/hold.csv"])
    pairs = {(r["clip"], r["start"]) for r in windows}
    check(len(pairs) == len(windows) == 30, "pan windows")
    for clip, start in pairs:
        spans = (map(int, s.split("+")) for s in library[clip]["other_start+n"].split())
        check(any(a <= int(start) and a+n >= int(start)+6 for a, n in spans), (clip, start))
    reference = None
    for group in ["fourway", "flowfit091", "chromagrad091", "ambicolor091", "robust091"]:
        rows = table(data[group]["regression.csv"])
        base = {(r["clip"], r["start"], r["n"], r["k"]): (r["sse"], r["border"])
                for r in rows if r["mode"] == "0"}
        if reference is None:
            reference = base
        check(len(base) == 1050 and base == reference, group)
    print("30 registered windows, 1050 common baseline frames across five experiments")


def performance(data):
    rows = table(data["cuda091"]["timing.csv"])
    for api in ("hlsl", "cuda"):
        samples = [r for r in rows if r["mode"] == "3" and r["n"] == "2" and r["backend"] == api]
        check(len(samples) == 120, api)
        times = [median(float(r[k]) for r in samples) for k in ("compute", "total")]
        print(api, "2x compute/total median ms", [round(v, 3) for v in times])
    wave = [r for r in table(data["wave16"]["quality.csv"]) if r["mode"] == "wave"]
    check(len(wave) == 6 and all(int(r["max"]) == 0 for r in wave), "wave quality")
    rows = table(data["multitime/ports"]["summary.csv"])
    for r in rows:
        if r["api"] == "d3d11" and r["n"] in ("4", "6"):
            print("D3D11", r["device"], r["n"], "paired %", round(float(r["paired_pct"]), 2))


def quality(data):
    grad = data["gradient091"]
    rows = table(grad["quality.csv"]) + table(grad["android/quality.csv"])
    devices = {(r["api"], r["device"]) for r in rows}
    check(len(devices) == 7 and len(rows) == 840, "gradient coverage")
    for device in devices:
        four = [r for r in rows if (r["api"], r["device"]) == device and r["n"] == "4"]
        for new, base in [("grad", "base"), ("edge1", "edge0")]:
            check(sum(int(r[new]) - int(r[base]) for r in four) < 0, device)
    oracle = data["oracle091"]
    tracks = table(oracle["curve/tracks.csv"])
    for mode in ("0", "1", "8", "9"):
        batch = [r for r in tracks if r["kind"] == "layer" and r["amount"] == "6"
                 and r["n"] == "6" and r["mode"] == mode]
        check(len(batch) == 6 and sum(int(r["shared"]) for r in batch) == 4222, mode)
        count = sum(int(r["samples"]) for r in batch)
        jitter = sum(float(r["jitter"]) for r in batch) / count
        print("6x synthetic mode", mode, "jitter px", round(jitter, 4))
    real = table(oracle["relaxed/real.csv"])
    check(len(real) == 540, "real comparisons")
    for n in "246":
        def border(mode):
            return sum(int(r["border"]) for r in real if r["n"] == n and r["mode"] == mode)
        print(n + "x real border SSE %", round(100 * (border("12") / border("0") - 1), 2))


if __name__ == "__main__":
    files, data = load()
    coverage(files, data)
    performance(data)
    quality(data)
