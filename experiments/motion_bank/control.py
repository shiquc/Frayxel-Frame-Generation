"""Match the stronger selector without the extra field. Save only offline crops."""
from contextlib import ExitStack
import csv
from itertools import permutations
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.motion_regions.check import (ROOT, FOCUS, endpoints, hd, rgba, variants, samples,
                                               contours, window, metrics, maxerr, guards, objects)


def inspect(seq, pred, clip, start, extrema):
    # Search fixed-size crops for opposite outcomes specific to the extra field.
    for j, ref in enumerate(seq[1:-1]):
        errors = [cv2.absdiff(ref, pred[key][j]).sum(2, dtype=np.int32) for key in pred]
        def sums(delta):
            return cv2.boxFilter(delta.astype(np.float32), -1, (208,128), anchor=(0,0),
                                 normalize=False)[:953,:1713]
        official, direct, bold = errors
        a, b = sums(official-bold), sums(direct-bold)
        for sign, tag in ((1, "gain"), (-1, "loss")):
            scores = np.minimum(sign*a, sign*b)
            y, x = np.unravel_index(scores.argmax(), scores.shape)
            if tag in extrema and extrema[tag][0] >= scores[y,x]:
                continue
            crop = np.s_[y:y+128, x:x+208]
            views = [ref[crop], *(im[j][crop] for im in pred.values())]
            metadata = [tag, clip, start, len(seq)-1, start+j+1, x, y, 208, 128,
                        *(int(cv2.norm(views[0], im, cv2.NORM_L1)) for im in views[1:])]
            extrema[tag] = scores[y,x], metadata, np.hstack(views)


def run(tmp, work):
    if ROOT in (work, *work.parents):
        raise ValueError(work)
    dest = work/"data"
    names = ("base", "direct", "bold")
    orders = list(permutations(names))
    extrema = {}
    with ExitStack() as stack:
        cards = {card: stack.enter_context(variants(work, card, names, False)) for card in (1, 0)}
        def table(name, header):
            f = stack.enter_context((dest/(name+".csv")).open("w", newline="", buffering=1))
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header.split())
            return w
        q = table("control", "group clip start n adapter method sse edge_l1 extra missing temporal bad")
        t = table("timing", "group clip start n adapter method round flow_ms fusion_ms")
        fixed = table("fixed", "clip start n adapter method region frame x y w h l1 bad")
        crops = table("crops", "outcome clip start n frame x y w h base_l1 direct_l1 bold_l1")
        for card, gpus in cards.items():
            guards({"direct": gpus["direct"]})
            with (dest/f"control-objects-{card}.csv").open("w", newline="") as f:
                objects(gpus, csv.writer(f, lineterminator="\n"))
        for group, stream in (("hd", hd(tmp)), ("main", samples(tmp/"frayxel-game-library"))):
            for clip, start, seq, timed in stream:
                n = len(seq)-1
                a, b, out = endpoints(seq)
                edges = [contours(z) for z in seq[1:-1]]
                targets = window(seq)
                ends = cv2.absdiff(*(cv2.cvtColor(z, cv2.COLOR_RGB2GRAY) for z in (seq[0], seq[-1])))
                motion = [cv2.bitwise_and(band, cv2.compare(ends, 24, cv2.CMP_GT)) for _, band in edges]
                for card, gpus in cards.items():
                    key = (group, clip, start, n, card)
                    pred = {}
                    for name, gpu in gpus.items():
                        if name != "direct" and not timed and (card == 0 or group != "hd"):
                            continue
                        rgba(gpu, a, b, n, out)
                        pred[name] = out.copy()
                    if timed:
                        for i in range(-6,24):
                            for name in orders[i%6]:
                                ms = rgba(gpus[name], a, b, n, out)
                                if min(ms) <= 0 or not np.array_equal(out, pred[name]):
                                    raise ValueError((key, name))
                                if i >= 0:
                                    t.writerow([*key, name, i, *ms])
                    pred = {k: np.ascontiguousarray(v[..., :3]) for k,v in pred.items()}
                    for region, (x, y, w, h) in FOCUS.get((clip, start, n), {}).items():
                        crop = np.s_[y:y+h, x:x+w]
                        for j, ref in enumerate(seq[1:-1], 1):
                            im = pred["direct"][j-1][crop]
                            fixed.writerow([clip, start, n, card, "direct", region, start+j,
                                            x, y, w, h, int(cv2.norm(im, ref[crop], cv2.NORM_L1)),
                                            int((maxerr(im, ref[crop]) > 32).sum())])
                            if card == 1:
                                path = dest/f"{region}-{start+j}-direct.png"
                                if not cv2.imwrite(str(path), cv2.cvtColor(im, cv2.COLOR_RGB2BGR)):
                                    raise OSError(path)
                    if group == "hd" and card == 1:
                        inspect(seq, pred, clip, start, extrema)
                    for name, result in pred.items():
                        if name != "direct" and not timed:
                            continue
                        stats = metrics(seq, targets, edges, result)
                        l1 = bad = 0
                        for j, im in enumerate(result):
                            ref = seq[j+1]
                            l1 += int(sum(cv2.sumElems(cv2.copyTo(cv2.absdiff(im, ref), motion[j]))))
                            bad += int((maxerr(im, ref) > 32).sum())
                        q.writerow([*key, name, stats[0], l1, *stats[1:3], sum(stats[3:6]), bad])
                print(group, clip, start, n, flush=True)
            if group == "hd":
                for tag, (_, row, im) in extrema.items():
                    crops.writerow(row)
                    for name, strip in [("all", im), ("trio", np.hstack([im[:,:416], im[:,624:]]))]:
                        if not cv2.imwrite(str(work/f"{tag}-{name}.png"), cv2.cvtColor(strip, cv2.COLOR_RGB2BGR)):
                            raise OSError(tag)


if __name__ == "__main__":
    cv2.setNumThreads(2)
    run(*(Path(s).resolve() for s in sys.argv[1:3]))
