"""Compare SDR performance profiles with the published v0.8.0 D3D11 runs."""
import csv
import os
import sys
import zlib
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from experiments.game_library.seen import lookup
from experiments.pan_luma.probe import render, pan
from experiments.pan_luma.real import clips, edge, load, scores
from experiments.pan_luma.follow import fast
from frayxel.gpu import D3D11

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT/"experiments/pan_luma/results"
MODES = ("perf", "all", "mixed", "fused")


def devices(stack, work, release, card):
    gpus = {}
    for i, name in enumerate(MODES):
        dll = work/"build/Release/probe.dll" if i == 3 else release/"frayxel_gpu.dll"
        with patch.dict(os.environ, FRAYXEL_DLL=str(dll)):
            g = stack.enter_context(D3D11(card, performance=True, half_flow=True))
        if not g.embedded_shaders or g.lib.fxSetLumaMode(g.handle, i):
            raise RuntimeError(g.lib.fxLastError())
        gpus[name] = g
    return gpus


def measure(root, work, release):
    cv2.setNumThreads(2)
    rows = load(ROOT/"docs/benchmarks/balanced/results/quality.csv")
    base = {(int(r["card"]), r["clip"], int(r["start"]), int(r["n"])): r for r in rows
            if r["api"] == "d3d11" and r["mode"] == "3"}
    assert len(base) == 104
    library = {r["id"]: r for r in load(ROOT/"experiments/game_library/tested.csv")}
    for _, c, s, n in base:
        assert lookup(library[c], s, s+n) == "EXACT"
    selected = {(c, s) for _, c, s, n in base}
    ranked = {(r["clip"], int(r["start"])) for r in load(ARCHIVE/"windows.csv") if fast(r)}
    assert len(selected) == 26
    extra = ranked - selected
    for c, s in extra:
        assert lookup(library[c], s, s+4) == "EXACT"
    print("registered", len(selected), "additional pans", len(extra), flush=True)
    worst = {}
    with ExitStack() as stack:
        file = stack.enter_context((work/"results/quality.csv").open("x", newline="", buffering=1))
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow("card clip start n group pan method width height crc32 changed sse l1 edge temporal".split())
        cards = {i: devices(stack, work, release, i) for i in (1, 0)}

        def run(c, s, seq, group):
            n = len(seq)-1
            bands = [edge(t) for t in seq[1:-1]]
            h, w = seq[0].shape[:2]
            for card, gpus in cards.items():
                for method, gpu in gpus.items():
                    out = render(gpu, seq)
                    assert out.shape == (n-1, h, w, 4) and out[..., 3].min() == 255
                    crc = zlib.crc32(out)
                    values = scores(seq, out, bands)
                    if method == "perf":
                        ref, err = out, values[0]
                        if group == "main":
                            r = base.pop((card, c, s, n))
                            assert (crc, err) == (int(r["new_crc"]), int(r["standard_sse"])), (card,c,s,n,crc,err)
                    changed = int(np.count_nonzero(out != ref))
                    writer.writerow([card,c,s,n,group,int((c,s) in ranked),method,w,h,crc,changed,*values])
                    if method == "perf" or group == "synthetic":
                        continue
                    ratio = values[0]/max(1,err)
                    if ratio > worst.get(method, -1):
                        worst[method] = ratio
                        delta = [cv2.norm(p,t,cv2.NORM_L2SQR)-cv2.norm(b,t,cv2.NORM_L2SQR)
                                 for p,b,t in zip(out,ref,seq[1:-1])]
                        j = int(np.argmax(delta))
                        for tag, image in (("truth",seq[j+1]),("perf",ref[j]),("test",out[j])):
                            assert cv2.imwrite(str(work/f"{method}-{tag}.png"),cv2.cvtColor(image,cv2.COLOR_RGBA2BGRA))
                        (work/f"{method}.txt").write_text(f"{card} {c} {s} {n} {j+1} {ratio}")

        for c,s,seq in clips(root, ARCHIVE, selected | extra):
            if (c,s) in selected:
                run(c,s,seq[:3],"main")
                run(c,s,seq,"main")
            else:
                run(c,s,seq,"extra")
            print(c,s,flush=True)
        assert not base
        for dx in (8, 15, 19, 23, 32, 48, 64):
            for direction in (1,-1):
                run("pattern",dx*direction,pan(dx*direction,2),"synthetic")


if __name__ == "__main__":
    measure(*(Path(p).resolve() for p in sys.argv[1:]))
