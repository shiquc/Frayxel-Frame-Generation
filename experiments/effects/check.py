"""Compare fixed 4x gameplay windows. No reference data are supplied to the shaders."""
import argparse
import csv
import hashlib
from contextlib import ExitStack
from itertools import islice
from pathlib import Path

import cv2
import numpy as np

from experiments.bursts.scan import endpoints, frames, rgba, variants
from experiments.coverage.diagnose import flow_grid
from experiments.game_library.seen import lookup

HERE = Path(__file__).resolve().parent
STAGES = ("warpA", "warpB", "warp", "repaired", "base", "trial", "blend")


def windows(root, bench_only=False):
    with (HERE.parent / "game_library/tested.csv").open(encoding="utf8") as f:
        known = {r["id"]: r for r in csv.DictReader(f)}
    with (HERE / "cases.csv").open() as f:
        cases = [r for r in csv.DictReader(f) if not bench_only or r["bench"] == "1"]
    for clip in dict.fromkeys(r["clip"] for r in cases):
        path = root / (clip + ".mp4")
        if not path.exists():
            path = root / "extra" / path.name
        row = known[clip]
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(path)
        selected = {int(r["start"]): r for r in cases if r["clip"] == clip}
        for start in selected:
            if lookup(row, start, start+4) != "EXACT":
                raise ValueError((clip, start))
        keep = {s+i for s in selected for i in range(5)}
        seq = {i: im for i, im in enumerate(islice(frames(path), max(keep)+1)) if i in keep}
        for start, case in selected.items():
            yield case, [seq[j] for j in range(start, start+5)]


def peak(im):
    return cv2.max(cv2.max(im[:, :, 0], im[:, :, 1]), im[:, :, 2])


def score(case, seq, gpus, card, dest, quality, bench):
    key = [case["clip"], case["start"], case["group"], card]
    a, b, out = endpoints(seq)
    x, y, w, h = (int(case[k]) for k in ("x", "y", "w", "h"))
    roi = np.s_[y:y+h, x:x+w]
    if seq[0][roi].shape != (h, w, 3):
        raise ValueError(case)
    pred = {}
    for method, gpu in gpus.items():
        rgba(gpu, a, b, 4, out)
        pred[method] = out.copy()
    if not np.array_equal(pred["probe"], pred["base"]):
        raise ValueError(("flow probe differs", key))
    cut = flow_grid(gpus["probe"], a.shape, 0)[..., 0] >= 16384
    if cut.any() != cut.all() or cut.all() != (case["group"] == "cut"):
        raise ValueError(("unexpected cut", key))
    for i in range(1, 4):
        ref = seq[i]
        data = {k: cv2.cvtColor(v[i-1], cv2.COLOR_RGBA2RGB) for k, v in pred.items()}
        data["blend"] = cv2.addWeighted(seq[0], 1-i/4, seq[-1], i/4, 0)
        base, trial = data["base"], data["trial"]
        whole = [int(cv2.norm(im, ref, cv2.NORM_L1)) for im in (base, trial)]
        crop = {k: im[roi] for k, im in data.items()}
        target = ref[roi]
        errors = [int(cv2.norm(crop[k], target, cv2.NORM_L1)) for k in STAGES]
        # Count lost highlights at a common threshold and new overbright pixels.
        bright = peak(target).astype(np.int16)
        lost = [int(((bright >= 180) & (bright - peak(crop[k]) >= 64)).sum())
                for k in STAGES]
        extra = [int(((peak(crop[k]) >= 180) & (peak(crop[k]) - bright >= 64)).sum())
                 for k in ("base", "trial")]
        changed = cv2.countNonZero(peak(cv2.absdiff(base, trial)))
        quality.writerow([*key, i, int(cut.all()), ref.size//3, changed, *whole,
                          w*h, *errors, *lost, *extra])
        if card == 1:
            tag = f"{key[0]}-{key[1]}-{i}"
            if case["group"] == "control":
                diff = cv2.blur(cv2.absdiff(base, trial).astype(np.float32).mean(2), (96, 96))
                cy, cx = np.unravel_index(diff.argmax(), diff.shape)
                px, py = np.clip(cx-120, 0, w-240), np.clip(cy-100, 0, h-200)
                area = np.s_[py:py+200, px:px+240]
            else:
                area = roi
            if not cut.all():
                for suffix, images in [
                    ("", [seq[0], ref, base, trial, seq[-1]]),
                    ("-stages", [ref, data["warpA"], data["warpB"], data["warp"],
                                 data["repaired"], base])]:
                    view = np.hstack([im[area] for im in images])
                    if not cv2.imwrite(str(dest / (tag+suffix+".png")), view[:, :, ::-1]):
                        raise OSError(tag)
    if case["bench"] == "1":
        for r in range(-8, 40):
            for method in (("trial", "base") if r % 2 else ("base", "trial")):
                ms = rgba(gpus[method], a, b, 4, out)
                if min(ms) <= 0 or not np.array_equal(out, pred[method]):
                    raise ValueError(("timing or unstable output", key, method, r))
                if r >= 0:
                    bench.writerow([*key, r, method, *ms])


def run(args):
    dest = args.dest.resolve()
    if HERE.parents[1] in (dest, *dest.parents):
        raise ValueError("Write screenshots outside the repository")
    dest.mkdir(exist_ok=True, parents=True)
    with ExitStack() as stack:
        def writer(name, columns):
            f = stack.enter_context((dest / (name+".csv")).open("w", newline=""))
            w = csv.writer(f, lineterminator="\n")
            w.writerow(columns.split())
            return w
        timing = writer("timing", "clip start group adapter round method flow_ms fusion_ms")
        quality = writer("quality", "clip start group adapter slot cut pixels changed full_base full_trial area "
                         + " ".join(STAGES) + " " + " ".join("lost_"+k for k in STAGES)
                         + " extra_base extra_trial")
        cards = {n: stack.enter_context(variants(args.engines.resolve(), n,
                  [*STAGES[:-1], "probe"], False)) for n in (1, 0)}
        for card, gpus in cards.items():
            print(card, gpus["base"].adapter, flush=True)
        for case, seq in windows(args.clips, args.bench_only):
            print(case["clip"], case["start"], flush=True)
            for card, gpus in cards.items():
                score(case, seq, gpus, card, dest, quality, timing)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("clips", "engines", "dest"):
        p.add_argument(arg, type=Path)
    p.add_argument("--bench-only", action="store_true", help="Repeat only the five timed windows")
    cv2.setNumThreads(2)
    run(p.parse_args())
