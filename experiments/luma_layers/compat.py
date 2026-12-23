"""Exercise the SDK tests, including explicit mixed mode and default HDR."""
import csv
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np

from experiments.luma_layers.build import ROOT, HERE, edit
from experiments.native_sdr import hdr
from experiments.game_library.seen import lookup

NAMES = ("base", "one", "two", "three", "four")


def prepare(work, release):
    src = work/"compat"
    src.mkdir()
    probe = (ROOT/"experiments/native_sdr/d3d11.cpp").read_text(encoding="utf8")
    probe = edit(probe, '#include "../../tests/texture_host.h"', '#include "texture_host.h"')
    marker = "    D3D11_TEXTURE2D_DESC d{};"
    (src/"probe.cpp").write_text(edit(probe, marker, """
    if (fxSetLumaMode(host.direct.get(), FX_LUMA_MIXED)) throw std::runtime_error(fxLastError());
"""+marker), encoding="utf8")
    rt = (ROOT/"tests/realtime.cpp").read_text(encoding="utf8")
    for line in ("    c.options = fast ? FXRT_HALF_FLOW : 0;",
                 "        c.options = (fp16 ? FXRT_SCRGB : FXRT_HDR10_PQ) | (fast ? FXRT_HALF_FLOW : 0);"):
        rt = edit(rt, line, line+"\n        c.lumaMode = FX_LUMA_MIXED;")
    (src/"realtime.cpp").write_text(rt, encoding="utf8")
    (src/"CMakeLists.txt").write_text(f"""cmake_minimum_required(VERSION 3.20)
project(compat LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN)
include_directories("{ROOT.as_posix()}/native" "{ROOT.as_posix()}/tests"
                    "{ROOT.as_posix()}/experiments/native_sdr")
link_libraries("{release.as_posix()}/frayxel_gpu.lib" d3d11 dxgi)
add_executable(mixed_rt realtime.cpp)
add_executable(mixed_probe probe.cpp)
""", encoding="utf8")
    subprocess.run(["cmake", "-S", src, "-B", src/"build", "-A", "x64"], check=True)
    subprocess.run(["cmake", "--build", src/"build", "--config", "Release"], check=True)
    for name in NAMES:
        d = src/name/"Release"
        d.mkdir(parents=True)
        shutil.copy2(work/(name+".dll"), d/"frayxel_gpu.dll")
        for app in ("frayxel_rt_test.exe", "frayxel_texture_test.exe", "sdr_d3d11.exe"):
            shutil.copy2(release/app, d/app)
        shutil.copy2(src/"build/Release/mixed_rt.exe", d)
        shutil.copy2(src/"build/Release/mixed_probe.exe", d/"sdr_mixed.exe")


def api(work, folder):
    with (work/"api.csv").open("x", newline="", buffering=1) as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["adapter", "method", "test", "status"])
        for card in (1, 0):
            for name in NAMES:
                d = work/"compat"/name
                for app, args in (("frayxel_rt_test", []), ("mixed_rt", []),
                                  ("frayxel_texture_test", [":frayxel-standard"]),
                                  ("frayxel_texture_test", [":frayxel-performance"])):
                    subprocess.run([d/"Release"/(app+".exe"), *args, str(card)],
                                   check=True, stdout=subprocess.DEVNULL)
                    w.writerow([card, name, app+"".join(args), "pass"])
                backend = "d3d11" if name == "base" else "mixed"
                hdr.check(SimpleNamespace(build=d, baseline=None), folder, backend, card)
                w.writerow([card, name, "hdr_"+backend, "pass"])
                # A build with a different mixed level count must leave default HDR unchanged.
                rgb = hdr.texture(641, 359)
                for fmt in ("scrgb", "hdr10"):
                    a = hdr.pack(rgb*13-.5 if fmt == "scrgb" else rgb, fmt)
                    b = np.roll(a, 15, axis=1)
                    out = hdr.probe(d, folder, "d3d11", card, fmt, 6, a, b)
                    if name == "base":
                        np.save(folder/(fmt+".npy"), out)
                    elif out.tobytes() != np.load(folder/(fmt+".npy")).tobytes():
                        raise ValueError((card, name, fmt))
                    w.writerow([card, name, fmt+"_default_bytes", "pass"])


def decode(root):
    with (HERE.parent/"hdr_display/clips.csv").open(encoding="utf8") as f:
        ledger = {r["sha256"]: r for r in csv.DictReader(f)}
    ff = next((root/"imageio_ffmpeg/binaries").glob("ffmpeg*.exe"))
    for filename, starts in (("src.mp4", (96, 180, 264)), ("jelly.mp4", (360, 540, 720))):
        path = root/filename
        row = ledger[hashlib.sha256(path.read_bytes()).hexdigest()]
        start, length = map(int, row["other_start+n"].split("+"))
        if lookup(row, start, start+length) != "EXACT":
            raise ValueError(path)
        for s in starts:
            if s < start or s+4 > start+length:
                raise ValueError(s)
            vf = (f"trim=start_frame={s}:end_frame={s+5},"
                  "zscale=w=1920:h=1080:matrixin=2020_ncl:rangein=limited:matrix=gbr:range=full,"
                  "format=gbrp10le,format=x2bgr10le")
            data = subprocess.check_output([ff, "-nostdin", "-v", "error", "-i", path, "-an",
                                            "-vf", vf, "-fps_mode", "passthrough", "-frames:v", "5",
                                            "-f", "rawvideo", "-pix_fmt", "x2bgr10le", "-"])
            yield row["id"], s, np.frombuffer(data, "<u4").reshape(5,1080,1920,1) | np.uint32(3 << 30)


def videos(work, folder, root):
    with (work/"pq.csv").open("x", newline="", buffering=1) as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("clip start n adapter method slot sse l1 changed".split())
        for clip, s, seq in decode(root):
            print(clip, s, flush=True)
            for n in (2, 4):
                for card in (1, 0):
                    for m in NAMES:
                        d = work/"compat"/m
                        def get(mode):
                            return hdr.probe(d, folder, mode, card, "hdr10", n, seq[0], seq[n])
                        if m == "base":
                            base = get("d3d11")
                            out = base
                        else:
                            if m != "four" and get("d3d11").tobytes() != base.tobytes():
                                raise ValueError(("default changed", clip, s, card, m))
                            out = get("mixed")
                        if not np.all((out >> 30) == 3):
                            raise ValueError("alpha")
                        for j, im in enumerate(out, 1):
                            sse = l1 = 0
                            for shift in (0, 10, 20):
                                diff = ((im >> shift) & 1023).astype(np.int32)
                                diff -= ((seq[j] >> shift) & 1023).astype(np.int32)
                                sse += int((diff*diff).sum(dtype=np.int64))
                                l1 += int(np.abs(diff).sum(dtype=np.int64))
                            w.writerow([clip, s, n, card, m, j, sse, l1, np.count_nonzero(im != base[j-1])])


if __name__ == "__main__":
    work, release, root = (Path(s).resolve() for s in sys.argv[1:4])
    if ROOT in (work, *work.parents) or not __debug__:
        raise ValueError("Use external directory with assertions enabled")
    with TemporaryDirectory(dir=work) as scratch:
        for part in sys.argv[4:] or ("build", "api", "videos"):
            if part == "build":
                prepare(work, release)
            elif part == "api":
                api(work, Path(scratch))
            elif part == "videos":
                videos(work, Path(scratch), root)
            else:
                raise ValueError(part)
