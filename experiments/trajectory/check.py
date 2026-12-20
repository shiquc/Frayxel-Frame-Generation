"""Fixed generic trajectory rule against the v0.7.5 RGBA8 path."""
import argparse
import csv
from itertools import islice, product
from pathlib import Path

import cv2
import numpy as np

from experiments.coverage.diagnose import regions, scene
from experiments.direction.validate import guards
from experiments.hand_motion import check as hand
from experiments.history.evaluate import clips, contours, metrics, window
from experiments.history.sequence import recorded
from experiments.side11.bench import rgba, variants


def cases(root):
    for tag, _, frames in clips(root, [2, 3, 4], 1920, "screen"):
        yield "clips", tag, frames
    for tag, _, frames in clips(root, [2], 3840, "screen"):
        yield "clips", tag, frames
    for k, (name, start) in enumerate([("gow", 50), ("spider", 24), ("skyrim", 288)]):
        for i, (_, frames, _) in enumerate(recorded(root, k, start, 3, 6)):
            yield "sequence", f"{name}/{start+3*i}", frames


def endpoints(frames):
    a, b = [cv2.cvtColor(im, cv2.COLOR_RGB2RGBA) for im in (frames[0], frames[-1])]
    return a, b, np.empty((len(frames)-2, *a.shape), np.uint8)


def games(gpus, root, writer):
    writer.writerow("group case width n method sse extra missing temporal".split())
    for group, tag, frames in cases(root):
        a, b, out = endpoints(frames)
        targets = window(frames)
        edges = [contours(im) for im in frames[1:-1]]
        for method, gpu in gpus.items():
            rgba(gpu, a, b, len(frames)-1, out)
            stats = metrics(frames, targets, edges, np.ascontiguousarray(out[..., :3]))
            writer.writerow([group, tag, a.shape[1], len(frames)-1, method, *stats[:3], sum(stats[3:6])])


def objects(gpus, writer):
    writer.writerow("seed camera speed method wide thin exposed common".split())
    for seed, camera, speed in product([41, 65], [-4, 0, 4], [4, 12, 24]):
        frames, labels = scene(seed, camera, speed)
        a, b, out = endpoints(frames)
        for method, gpu in gpus.items():
            rgba(gpu, a, b, 4, out)
            sums = np.zeros(4, dtype=np.int64)
            for i, pred in enumerate(out, 1):
                mask = regions(labels, camera, i)
                err = cv2.absdiff(pred[..., :3], frames[i])
                for j, zone in enumerate((mask["wide"], mask["thin"], mask["A_only"] | mask["B_only"],
                                          mask["both"])):
                    sums[j] += int(err[zone].sum())
            writer.writerow([seed, camera, speed, method, *sums])


def timing(gpus, root, writer):
    writer.writerow("case width n round method flow fusion".split())
    for width, rates in [(1920, [2, 4]), (3840, [2])]:
        for tag, _, frames in islice(clips(root, rates, width, "screen"), 2*len(rates)):
            a, b, out = endpoints(frames)
            n = len(frames)-1
            for i in range(-6, 24):
                for method in (("base", "trial") if i%2 else ("trial", "base")):
                    times = rgba(gpus[method], a, b, n, out)
                    if not all(0 < t < 10000 for t in times):
                        raise ValueError("Invalid GPU timestamps")
                    if i >= 0:
                        writer.writerow([tag, width, n, i, method, *times])


def hand_test(gpu, writer, adapter, fast):
    # Fixed subset of the original diagnostic, three displacements each way.
    for scale in (1, 2):
        bg, skin, mask = hand.scene(scale, 41)
        out = np.empty((1, *bg.shape), np.uint8)
        for axis in ("x", "y"):
            for step, (p, q) in enumerate([(-4, -3), (-3, -1), (-1, 2)]):
                a = hand.pose(bg, skin, mask, axis, p*24*scale)[0]
                b = hand.pose(bg, skin, mask, axis, q*24*scale)[0]
                truth, x, y = hand.pose(bg, skin, mask, axis, (p+q)*12*scale)
                key = adapter, fast, bg.shape[1], 41, axis, step
                for blur in ([None, (bg, 24)] if scale == 2 and step == 1 else [None]):
                    hand.probe(gpu, writer, key, a, b, truth, out, x, y, axis, (q-p)*24*scale, scale, blur)


def evaluate(args):
    for adapter, fast in product(args.adapters, [0, 1]):
        with variants(args.folder, adapter, ["base", "trial"], bool(fast)) as gpus:
            def output(name):
                return (args.folder / f"{name}-{adapter}-{fast}.csv").open("w", newline="", buffering=1)

            def rows(f):
                return csv.writer(f, lineterminator="\n")

            print(adapter, fast, args.test, flush=True)
            if args.test == "timing":
                with output("timing") as f:
                    timing(gpus, args.clips, rows(f))
            elif args.test == "hand":
                for name, gpu in gpus.items():
                    with output("hand-"+name) as f:
                        writer = rows(f)
                        writer.writerow(("adapter fast width seed axis step shift blur expected found "
                                         "iou aligned dx dy digits_mae palm_mae").split())
                        hand_test(gpu, writer, adapter, fast)
            else:
                guards(gpus)
                with output("objects") as f:
                    objects(gpus, rows(f))
                with output("games") as f:
                    games(gpus, args.clips, rows(f))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("test", choices=["quality", "timing", "hand"])
    p.add_argument("--adapters", type=int, nargs="+", default=[1, 0])
    cv2.setNumThreads(2)
    evaluate(p.parse_args())
