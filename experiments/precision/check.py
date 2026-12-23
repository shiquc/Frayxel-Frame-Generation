"""Profile fixed 1080p frames and score against the registered real frames."""
import csv
import ctypes as ct
from contextlib import ExitStack
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.motion_regions.check import endpoints, guards, hd, measure, rgba, variants
from experiments.precision.build import METHODS, ROOT


def profile(key, seq, gpus, writer):
    a, b, out = endpoints(seq)
    names = list(gpus)
    refs = {}
    for i in range(-8, 32):
        direction = -1 if i // len(names) % 2 else 1
        for j in range(len(names)):
            m = names[(i + j * direction) % len(names)]
            ms = rgba(gpus[m], a, b, len(seq)-1, out)
            if m not in refs:
                refs[m] = out.copy()
            if not np.array_equal(refs[m], out) or not all(0 < x < 1000 for x in ms):
                raise ValueError((key, m, i, ms))
            if i >= 0:
                writer.writerow([*key, m, i, *ms])


def run(root, work, dest):
    if ROOT in (dest, *dest.parents):
        raise ValueError("Store images outside the repository")
    dest.mkdir(parents=True)
    with (ROOT/"experiments/motion_bank/results/hd/quality.csv").open() as f:
        baseline = {(r["clip"], int(r["start"]), int(r["n"]), int(r["adapter"])): int(r["sse"])
                    for r in csv.DictReader(f) if r["method"] == "base"}
    with ExitStack() as stack:
        tables = {}
        for name, cols in {
            "devices": "adapter name min16_support",
            "timing": "clip start n adapter method round flow_ms fusion_ms",
            "quality": "clip start n adapter method width height changed l1 sse edge_l1 edge_pixels "
                       "extra missing temporal moving bad recover harm",
            "regions": "clip start n adapter method region frame x y w h l1 bad",
        }.items():
            f = stack.enter_context((dest/(name+".csv")).open("w", newline="", buffering=1))
            tables[name] = csv.writer(f, lineterminator="\n")
            tables[name].writerow(cols.split())
        cards = {}
        for card in (1, 0):
            gpus = cards[card] = stack.enter_context(variants(work, card, METHODS, False))
            for m, mode in (("u8", 1), ("mixed", 2), ("u8min16", 1)):
                gpu = gpus[m]
                if gpu.lib.fxSetLumaMode(gpu.handle, mode):
                    raise RuntimeError(gpu.lib.fxLastError())
            query = gpus["fp32"].lib.precisionSupport
            query.argtypes = [ct.c_void_p]
            info = [card, gpus["base"].adapter, query(gpus["fp32"].handle)]
            print(info, flush=True)
            tables["devices"].writerow(info)
            guards(gpus)
        for clip, start, seq, timed in hd(root):
            n = len(seq)-1
            if start not in (68, 188, 240, 272):
                continue
            print(clip, start, n, flush=True)
            for card, gpus in cards.items():
                key = (clip, start, n, card)
                if key not in baseline:
                    raise ValueError(key)
                if timed:
                    profile(key, seq, gpus, tables["timing"])
                measure(clip, start, seq, False, card, gpus, tables, dest, baseline)


if __name__ == "__main__":
    cv2.setNumThreads(2)
    run(*(Path(s).resolve() for s in sys.argv[1:]))
