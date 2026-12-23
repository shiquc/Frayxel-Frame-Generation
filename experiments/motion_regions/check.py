"""Compare independently built search variants with recorded intermediate frames."""
from contextlib import ExitStack
import csv
import hashlib
from itertools import permutations
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.confidence.evaluate import BOXES
from experiments.direction.validate import guards
from experiments.motion_regions.build import FOLLOW, METHODS, ROOT
from experiments.sparse_budget.check import (SOURCES, contours, endpoints, lookup, metrics,
                                             rgba, samples, variants, window)
from experiments.trajectory.check import objects

STARTS = (188, 192, 196, 200, 240, 268, 272, 276, 280)
FOCUS = {("17", 68, 3): BOXES, ("3", 188, 4): {"border": (1280, 984, 175, 80)},
         ("7", 272, 4): {"rope": (1734, 740, 175, 80)}}


def hd(root):
    with (ROOT/"experiments/game_library/tested.csv").open(encoding="utf8") as f:
        rows = {r["sha256"]: r for r in csv.DictReader(f)}
    for tag, path, _ in SOURCES:
        if tag not in ("gow", "stranger", "hunter", "wwe"):
            continue
        path = root/path
        row = rows[hashlib.sha256(path.read_bytes()).hexdigest()]
        spans = [(s, n) for s in STARTS for n in (2, 4)]
        if tag == "gow":
            spans.insert(0, (68, 3))
        if any(lookup(row, s, s+n) != "EXACT" for s, n in spans):
            raise ValueError(path)
        cap = cv2.VideoCapture(str(path))
        pos = 0
        recent = {}
        try:
            for start, n in spans:
                while pos <= start+n:
                    if not cap.grab():
                        raise EOFError(path)
                    if pos >= start:
                        ok, im = cap.retrieve()
                        if not ok:
                            raise EOFError(path)
                        im = cv2.resize(im[:im.shape[1]*9//16], (1920, 1080), interpolation=cv2.INTER_AREA)
                        recent[pos] = cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
                    pos += 1
                recent = {k: v for k, v in recent.items() if k >= start}
                yield row["id"], start, [recent[i] for i in range(start, start+n+1)], start == 240
        finally:
            cap.release()


def maxerr(x, y):
    r, g, b = cv2.split(cv2.absdiff(x, y))
    return cv2.max(cv2.max(r, g), b)


def measure(clip, start, seq, timed, card, gpus, tables, dest, history):
    a, b, out = endpoints(seq)
    n = len(seq)-1
    key = (clip, start, n, card)
    pred = {}
    for name, gpu in gpus.items():
        rgba(gpu, a, b, n, out)
        pred[name] = out.copy()
    if timed:
        order = list(permutations(gpus))
        for i in range(-8, 24):
            for m in order[i]:
                ms = rgba(gpus[m], a, b, n, out)
                if min(ms) <= 0 or not np.array_equal(out, pred[m]):
                    raise ValueError(("unstable", key, m, i))
                if i >= 0:
                    tables["timing"].writerow([*key, m, i, *ms])
    pred = {k: np.ascontiguousarray(v[..., :3]) for k, v in pred.items()}
    edges = [contours(z) for z in seq[1:-1]]
    targets = window(seq)
    ends = cv2.absdiff(*(cv2.cvtColor(z, cv2.COLOR_RGB2GRAY) for z in (seq[0], seq[-1])))
    motion = [cv2.bitwise_and(band, cv2.compare(ends, 24, cv2.CMP_GT)) for _, band in edges]
    baseline = [maxerr(x, y) for x, y in zip(seq[1:-1], pred["base"])]
    for name, result in pred.items():
        stats = metrics(seq, targets, edges, result)
        if name == "base" and key in history and history[key] != stats[0]:
            raise ValueError(("historical SSE", key))
        l1 = edge_l1 = changed = bad = harm = recover = 0
        for j, im in enumerate(result):
            ref = seq[j+1]
            err = maxerr(im, ref)
            l1 += int(cv2.norm(im, ref, cv2.NORM_L1))
            edge_l1 += int(sum(cv2.sumElems(cv2.copyTo(cv2.absdiff(im, ref), motion[j]))))
            changed += cv2.countNonZero(maxerr(im, pred["base"][j]))
            bad += int((err > 32).sum())
            recover += int(((baseline[j] > 32) & (err <= 16)).sum())
            harm += int(((baseline[j] <= 16) & (err > 32)).sum())
        tables["quality"].writerow([*key, name, a.shape[1], a.shape[0], changed, l1, stats[0],
                                    edge_l1, sum(map(cv2.countNonZero, motion)), *stats[1:3],
                                    sum(stats[3:6]), stats[6], bad, recover, harm])
    for region, (x, y, w, h) in FOCUS.get(key[:3], {}).items():
        crop = np.s_[y:y+h, x:x+w]
        for j, ref in enumerate(seq[1:-1]):
            images = [ref[crop]]
            for m, result in pred.items():
                im = result[j][crop]
                images.append(im)
                tables["regions"].writerow([*key, m, region, start+j+1, x, y, w, h,
                                            int(cv2.norm(im, images[0], cv2.NORM_L1)),
                                            int((maxerr(im, images[0]) > 32).sum())])
            if card == 1:
                path = dest/f"{region}-{start+j+1}.png"
                if not cv2.imwrite(str(path), cv2.cvtColor(np.hstack(images), cv2.COLOR_RGB2BGR)):
                    raise OSError(path)


def run(root, work, dest, group, methods):
    if ROOT in (dest, *dest.parents):
        raise ValueError("Store crops outside the repository")
    dest.mkdir(exist_ok=True, parents=True)
    hd_group = group == "hd"
    history = {}
    for part, n in (("hd2", 2), ("hd4", 4), ("main", 4)):
        with (ROOT/f"experiments/sparse_budget/results/{part}/quality.csv").open() as f:
            for r in csv.DictReader(f):
                if r["method"] == "base":
                    history[r["clip"], int(r["start"]), n, int(r["adapter"])] = int(r["sse"])
    with ExitStack() as stack:
        tables = {}
        for name, fields in {
            "quality": "width height changed l1 sse edge_l1 edge_pixels extra missing temporal moving bad recover harm",
            "timing": "round flow_ms fusion_ms",
            "regions": "region frame x y w h l1 bad",
        }.items():
            if not hd_group and name == "regions":
                continue
            f = stack.enter_context((dest/(name+".csv")).open("w", newline="", buffering=1))
            tables[name] = csv.writer(f, lineterminator="\n")
            tables[name].writerow(("clip start n adapter method "+fields).split())
        cards = {n: stack.enter_context(variants(work, n, methods, False)) for n in (1, 0)}
        for card, gpus in cards.items():
            print(card, gpus["base"].adapter, flush=True)
            if hd_group:
                guards(gpus)
                with (dest/f"objects-{card}.csv").open("w", newline="") as f:
                    objects(gpus, csv.writer(f, lineterminator="\n"))
        stream = hd(root) if hd_group else samples(root/"frayxel-game-library")
        for clip, start, seq, timed in stream:
            print(clip, start, len(seq)-1, timed, flush=True)
            for card, gpus in cards.items():
                measure(clip, start, seq, timed, card, gpus, tables, dest, history)


if __name__ == "__main__":
    cv2.setNumThreads(2)
    root, work, dest = (Path(p).resolve() for p in sys.argv[1:4])
    follow = "--follow" in sys.argv[4:]
    for group in [g for g in sys.argv[4:] if g != "--follow"] or ("hd", "main"):
        run(root, work, dest/group, group, FOLLOW if follow else METHODS)
