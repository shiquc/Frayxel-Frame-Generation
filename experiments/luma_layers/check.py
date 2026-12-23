"""Regression and GPU time on registered recordings. Keep all images outside git."""
import csv
import hashlib
from contextlib import ExitStack, contextmanager
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.luma_layers.build import HERE, ROOT, METHODS
from experiments.motion_regions.check import hd, samples, measure, variants, guards, endpoints, rgba
from experiments.game_library.seen import lookup
from experiments.history.evaluate import SOURCES


def extra(root):
    with (HERE.parent/"game_library/tested.csv").open(encoding="utf8") as f:
        rows = {r["sha256"]: r for r in csv.DictReader(f)}
    for _, name, _ in SOURCES+[("kena", "frayxel-gameplay-ab-20261213/clips/kena.mp4", [])]:
        path = root/name
        row = rows[hashlib.sha256(path.read_bytes()).hexdigest()]
        cap = cv2.VideoCapture(str(path))
        pos = 0
        try:
            for start in (137, 380, 525):
                for n in (2, 4):
                    if lookup(row, start, start+n) not in ("KNOWN_CLIP_UNCONFIRMED_RANGE", "EXACT"):
                        raise ValueError((row["id"], start, n))
                seq = []
                while pos <= start+4:
                    if not cap.grab():
                        raise EOFError(path)
                    if pos >= start:
                        ok, image = cap.retrieve()
                        if not ok:
                            raise EOFError(path)
                        w = min(image.shape[1], 1920)
                        image = cv2.resize(image[:image.shape[1]*9//16], (w, w*9//16),
                                           interpolation=cv2.INTER_AREA)
                        seq.append(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
                    pos += 1
                for n in (2, 4):
                    yield row["id"], start, seq[:n+1], False
        finally:
            cap.release()


@contextmanager
def devices(work, card, methods=METHODS):
    with variants(work, card, methods, False) as gpus:
        for m, g in gpus.items():
            mode = {"base": 0, "all8": 1}.get(m, 2)
            if g.lib.fxSetLumaMode(g.handle, mode):
                raise RuntimeError(g.lib.fxLastError())
        yield gpus


def profile(key, seq, gpus, writer, repeats=24):
    a, b, out = endpoints(seq)
    names = list(gpus)
    refs = {}
    for i in range(-8, repeats):
        step = -1 if (i//len(names)) % 2 else 1
        for j in range(len(names)):
            m = names[(i+j*step) % len(names)]
            ms = rgba(gpus[m], a, b, len(seq)-1, out)
            if m not in refs:
                refs[m] = out.copy()
            if not np.array_equal(out, refs[m]) or not all(0 < v < 1000 for v in ms):
                raise ValueError((key, i, m, ms))
            if i >= 0:
                writer.writerow([*key, m, i, *ms])


def table(stack, dest, name, fields):
    f = stack.enter_context((dest/(name+".csv")).open("x", newline="", buffering=1))
    w = csv.writer(f, lineterminator="\n")
    w.writerow(("clip start n adapter method "+fields).split())
    return w


def run(root, work, group):
    dest = work/group
    if ROOT in (dest, *dest.parents):
        raise ValueError("Use external storage")
    dest.mkdir()
    ref = {}
    if group != "extra":
        with (HERE.parent/"motion_bank/results"/group/"quality.csv").open() as f:
            ref = {(r["clip"], int(r["start"]), int(r["n"]), int(r["adapter"])): int(r["sse"])
                   for r in csv.DictReader(f) if r["method"] == "base"}
    with ExitStack() as stack:
        writers = {
            "quality": table(stack, dest, "quality", "width height changed l1 sse edge_l1 edge_pixels "
                             "extra missing temporal moving bad recover harm"),
        }
        if group != "extra":
            writers["timing"] = table(stack, dest, "timing", "round flow_ms fusion_ms")
        if group == "hd":
            writers["regions"] = table(stack, dest, "regions", "region frame x y w h l1 bad")
        cards = {i: stack.enter_context(devices(work, i)) for i in (1, 0)}
        for i, gpus in cards.items():
            print(i, gpus["base"].adapter, flush=True)
            guards(gpus)
        stream = {"extra": extra(root), "hd": hd(root), "main": samples(root/"frayxel-game-library")}[group]
        for clip, start, seq, timed in stream:
            print(clip, start, len(seq)-1, timed, flush=True)
            for card, gpus in cards.items():
                key = (clip, start, len(seq)-1, card)
                if group != "extra" and key not in ref:
                    raise ValueError(key)
                if timed:
                    profile(key, seq, gpus, writers["timing"])
                measure(clip, start, seq, False, card, gpus, writers, dest, ref)


if __name__ == "__main__":
    cv2.setNumThreads(2)
    for group in sys.argv[3:] or ("hd", "main", "extra"):
        run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), group)
