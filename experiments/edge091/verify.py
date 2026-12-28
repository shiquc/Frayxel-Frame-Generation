"""Check archive integrity and summarize saved measurements without executing archived code."""
import csv
import hashlib
import io
import statistics
import zipfile
from pathlib import Path, PurePosixPath

ARCHIVE = Path(__file__).with_name("records.zip")
SHA256 = "dcf66cc9c4491f629ceb3dc2c7da6f30b0ed320ac8126da905720f31ddba6be9"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(z):
    with z.open("manifest.csv") as f:
        rows = list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8")))
    names = {r["path"] for r in rows}
    require(len(rows) == len(names) == len(z.namelist()) - 1, "duplicate or extra entry")
    require(names | {"manifest.csv"} == set(z.namelist()), "manifest mismatch")
    for r in rows:
        name = r["path"]
        p = PurePosixPath(name)
        require(not p.is_absolute() and ".." not in p.parts and "\\" not in name and ":" not in name, name)
        data = z.read(name)
        require(len(data) == int(r["size"]) and hashlib.sha256(data).hexdigest() == r["sha256"], name)
    print("Verified", len(names), "files")


def mean(rows, field):
    return statistics.mean(float(r[field]) for r in rows)


def summarize(z):
    def read(folder, table):
        with z.open("frayxel-" + folder + "/" + table + ".csv") as f:
            return list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline="")))

    raw = read("edgefix4-090", "raw")
    games = [r for r in raw if r["s"] not in ("yaw", "pitch")]
    require((len(raw), len(games)) == (2250, 1750), "V4 sample count")
    for v in ("v3", "v4"):
        delta = [float(r[v]) - float(r["fx"]) for r in games]
        print(v, len(games), "MAE %.4f -> %.4f" % (mean(games, "fx"), mean(games, v)),
              "better/worse", sum(d < -0.5 for d in delta), sum(d > 0.5 for d in delta))
    for scene in ("yaw", "pitch"):
        rows = [r for r in raw if r["s"] == scene and r["n"] == "2"]
        print(scene, "2x missing %", [round(100 * mean(rows, v + "missing") / mean(rows, v + "truth"), 3)
                                      for v in ("fx", "v4")])
    mc = read("edgefix4-090", "mc_raw")
    print("MC", len(mc), "MAE %.4f -> %.4f" % (mean(mc, "fx_edge"), mean(mc, "v4_edge")))
    for folder, table, variant in (("perspective", "mc", "persp"), ("perspective", "guard", "safe"),
                                   ("history", "mc", "exit")):
        rows = [r for r in read(folder + "-091", table) if int(r["k"])]
        print(folder, variant, len(rows), "MAE %.4f -> %.4f" % (mean(rows, "edgeE"), mean(rows, variant + "E")))
    sim = [r for r in read("inputfps-091", "sim120") if int(r["tick"]) % 6 and int(r["tick"]) % 9]
    for fps in ("30", "40", "60"):
        rows = [r for r in sim if r["fps"] == fps]
        print("Sim", fps, len(rows), "MAE %.3f" % mean(rows, "err"))
    guide = read("guide-091", "game")
    for v in ("edge", "sharp", "dual"):
        rows = [r for r in guide if r["variant"] == v]
        print("Guide", v, len(rows), "MAE %.4f" % mean(rows, "mae"))
    hud = read("hud-auto-091", "hud_final")
    real = read("hud-auto-091", "real2")
    for mode in ("edge", "zone", "motion", "stroke"):
        rows = [r for r in hud if r["mode"] == mode]
        require(len(rows) == 192, "HUD sample count")
        print("HUD", mode, "template MAE %.3f" % mean(rows, "mae"),
              "frac > 10%", sum(float(r["frac"]) > 0.1 for r in rows))
        if mode in ("motion", "stroke"):
            rows = [r for r in real if r["mode"] == mode]
            print("  holdout", len(rows), "help12 %.2f hurt12 %.2f" % (mean(rows, "help12"), mean(rows, "hurt12")))
    bench = read("hud-auto-091", "bench2")
    for n in ("2", "4", "6"):
        times = []
        for v in ("edge", "motion", "stroke"):
            values = [float(r["total"]) for r in bench if r["n"] == n and r["variant"] == v]
            require(len(values) == 240, "timing sample count")
            times.append(statistics.median(values))
        print(n + "x P50 ms (edge motion stroke) %.5f %.5f %.5f" % tuple(times),
              "stroke %+.2f%%" % (100 * (times[2] / times[0] - 1)))


if __name__ == "__main__":
    require(hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() == SHA256, "archive SHA-256 mismatch")
    with zipfile.ZipFile(ARCHIVE) as archive:
        verify(archive)
        summarize(archive)
