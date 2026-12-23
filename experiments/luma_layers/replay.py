"""Confirm the two-level option with independent timings and consecutive batches."""
from contextlib import ExitStack
import csv
import ctypes as ct
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.luma_layers.check import devices, extra, profile, table, rgba, lookup, ROOT, HERE
from experiments.ui_flicker.check import BOXES, COUNT, START, SOURCES, decode, recordings, crops
from experiments.ui_flicker.measure import gray
from experiments.hud.evaluate import evaluate


def screen(seq, tag):
    result = {}
    for name, box in BOXES[tag].items():
        ref = gray(crops(seq, box))
        med = np.median(ref, axis=0).astype(np.float32)
        result[name] = ref, (med > 100) & (med-cv2.blur(med, (11, 11)) >= 20)
    return result


def replay(gpu, row, frames, boxes, w):
    clip, card, method, n = row
    output = np.empty((n-1, *frames[0].shape), np.uint8)
    rgba(gpu, frames[0], frames[0], n, output)
    if not np.all(output == frames[0]):
        raise ValueError(("static", row))
    for i in range(0, COUNT, n):
        b = frames[i+n]
        if i == 0:
            rgba(gpu, frames[0], b, n, output)
        elif gpu.lib.fxInterpolateNext(gpu.handle, b.shape[1], b.shape[0], b.ctypes.data,
                                       n, output.ctypes.data, output.nbytes, ct.byref(gpu.timing)):
            raise RuntimeError(gpu.lib.fxLastError())
        if i+n == COUNT:
            other = np.empty_like(output)
            rgba(gpu, frames[i], b, n, other)
            if not np.array_equal(output, other):
                raise ValueError(("continuation", row))
        sse = l1 = changed = 0
        for j, im in enumerate(output, 1):
            truth = frames[i+j]
            sse += int(cv2.norm(im, truth, cv2.NORM_L2SQR))
            l1 += int(cv2.norm(im, truth, cv2.NORM_L1))
            changed += int(not np.array_equal(im, b) and not np.array_equal(im, frames[i]))
        dark = bright = eligible = 0
        for name, (ref, edge) in boxes.items():
            segment = ref[i:i+n+1]
            low, high = segment.min(0), segment.max(0)
            mask = edge & (high-low <= 16)
            pred = gray(crops(output, BOXES[clip][name]))
            dark += int(((low-pred >= 32) & mask).sum())
            bright += int(((pred-high >= 32) & mask).sum())
            eligible += int(mask.sum())*(n-1)
        w.writerow([*row, START+i, sse, l1, changed, eligible, dark, bright])


def run(root, work, parts):
    if ROOT in (work, *work.parents):
        raise ValueError("Use external storage")
    with ExitStack() as stack:
        cards = {i: stack.enter_context(devices(work, i, ("base", "two"))) for i in (0, 1)}
        if "hud" in parts:
            for card, gpus in cards.items():
                evaluate(gpus, work/f"hud-{card}.csv", 2, (2, 4, 6))
        if "time" in parts:
            writer = table(stack, work, "confirm", "round flow_ms fusion_ms")
            for clip, start, seq, _ in extra(root):
                if start == 380 and seq[0].shape[1] == 1920:
                    print(clip, len(seq)-1, flush=True)
                    for i, gpus in cards.items():
                        profile((clip, start, len(seq)-1, i), seq, gpus, writer, 32)
        if "series" in parts:
            with (HERE.parent/"game_library/tested.csv").open(encoding="utf8") as f:
                ledger = {r["id"]: r for r in csv.DictReader(f)}
            writer = csv.writer(stack.enter_context((work/"series.csv").open("x", newline="", buffering=1)),
                                lineterminator="\n")
            writer.writerow("scene adapter method n start sse l1 nonendpoint eligible dark bright".split())
            for tag, name, _ in SOURCES:
                if tag not in BOXES:
                    continue
                row = ledger[Path(name).stem]
                frames = decode(root/name, recordings())
                boxes = screen(frames, tag)
                for n in (2, 3, 4, 5, 6):
                    if any(lookup(row, s, s+n) != "EXACT" for s in range(START, START+COUNT, n)):
                        raise ValueError(tag)
                    print(tag, n, flush=True)
                    for card, gpus in cards.items():
                        for m, gpu in gpus.items():
                            replay(gpu, (tag, card, m, n), frames, boxes, writer)
                del frames


if __name__ == "__main__":
    cv2.setNumThreads(2)
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3:] or ("hud", "time"))
