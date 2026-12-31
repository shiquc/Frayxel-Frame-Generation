"""Verify the archive and both D3D11 comparisons using only the standard library."""
import csv
import hashlib
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def check_timings(folder, baseline):
    data = read_csv(folder / ("timings.csv" if baseline else "latency.csv"))
    summary = read_csv(folder / ("timing-summary.csv" if baseline else "latency-summary.csv"))
    assert len(data) == 7920
    totals = [r for r in summary if r["scene"] == "all"]
    assert len(totals) == 6
    for row in totals:
        tier = {"standard": "0", "balanced": "2"}.get(row["tier"], row["tier"])
        n = row["multiplier" if baseline else "n"]
        delta = sorted(
            (float(r["on_flow"]) + float(r["on_fusion"]))
            - (float(r["off_flow"]) + float(r["off_fusion"]))
            for r in data if r["tier"] == tier and r["mult"] == n
        )
        assert len(delta) == 9 * 120 * 4 // int(n)
        p50 = statistics.median(delta)
        p95 = statistics.quantiles(delta, n=100, method="inclusive")[94]
        assert abs(p50 - float(row["added_p50_ms" if baseline else "delta"])) < 1e-6
        assert abs(p95 - float(row["delta_p95_ms" if baseline else "p95"])) < 1e-6


def verify():
    if not __debug__:
        raise RuntimeError("Run without -O to enable data checks")
    archive = ROOT / "records.zip"
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    expected = (ROOT / "records.zip.sha256").read_text(encoding="ascii").strip()
    if expected != digest + "  records.zip":
        raise ValueError("Archive SHA-256 mismatch")
    index = read_csv(ROOT / "index.csv")
    with tempfile.TemporaryDirectory() as tmp, ZipFile(archive) as z:
        folder = Path(tmp)
        assert sorted(z.namelist()) == sorted(r["file"] for r in index)
        for item in index:
            data = z.read(item["file"])
            assert len(data) == int(item["bytes"])
            assert hashlib.sha256(data).hexdigest() == item["sha256"], item["file"]
        z.extractall(folder)
        base = folder / "supporting/rail-natural092"
        frames = read_csv(base / "frames.csv")
        assert len(frames) == 4500
        assert all(int(r["changed_pixels"]) == 0 and r["off_error_sum"] == r["on_error_sum"]
                   for r in frames)
        walk = read_csv(base / "walk.csv")
        for mode in ("standard", "balanced"):
            rows = [r for r in walk if r["mode"] == mode]
            assert len(rows) == 674
            assert [r["ref"] for r in rows if int(r["changed_pixels"])] == ["1069"]
        check_timings(base, True)
        check_timings(folder, False)
        print("OK. Baseline outputs, extended walk and both timing distributions.", flush=True)
        subprocess.run([sys.executable, "-I", "-B", str(folder / "audit.py")], check=True)


if __name__ == "__main__":
    verify()
