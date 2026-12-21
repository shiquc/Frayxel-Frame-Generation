"""Build a local gameplay reference set. Use guard only on held-out source frames."""
import argparse
import csv
import hashlib
from pathlib import Path

import cv2
import numpy as np

from experiments.history.evaluate import contours, metrics, window
from experiments.trajectory.check import endpoints, rgba, variants

HERE = Path(__file__).resolve().parent


def displacement(a, b):
    p = cv2.goodFeaturesToTrack(a, 240, .01, 6)
    if p is None:
        return 0., 0., 0
    q, status, err = cv2.calcOpticalFlowPyrLK(a, b, p, None, winSize=(19, 19), maxLevel=3)
    valid = (status.ravel() == 1) & (err.ravel() < 20)
    delta = (q-p).reshape(-1, 2)[valid]
    if len(delta) < 12:
        return 0., 0., 0
    med = np.median(delta, axis=0)
    return med[0], med[1], int((np.linalg.norm(delta-med, axis=1) < 4).sum())


def scan(path, expected):
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    options = []
    seq = []
    n = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]
        scale = 384/max(h, w)
        small = cv2.resize(frame, (round(w*scale), round(h*scale)), interpolation=cv2.INTER_AREA)
        seq.append(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
        n += 1
        if len(seq) != 5:
            continue
        steps = [cv2.absdiff(a, b).mean() for a, b in zip(seq, seq[1:])]
        if min(steps) >= 1 and max(steps) < 4*min(steps) and max(steps) < 65:
            dx, dy, support = displacement(seq[0], seq[-1])
            options.append((n-5, np.mean(steps), dx/scale, dy/scale, support))
        seq.clear()
    cap.release()
    if n != expected:
        raise ValueError((path, n, expected))
    picked = []
    for label, score in [('vertical', lambda t: abs(t[3]) if t[4]>=20 else 0),
                         ('motion', lambda t: t[1]), ('spread', lambda t: -abs(t[0]-n*.5))]:
        choices = [t for t in options if all(abs(t[0]-v[1]) >= 20 for v in picked)]
        if choices and (label != 'vertical' or max(map(score, choices)) >= 8):
            picked.append((label, *max(choices, key=score)))
    return [w, h, round(fps, 3), n, len(options), len(picked), hashlib.sha256(path.read_bytes()).hexdigest()], picked


def evaluate(path, start, gpus):
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_FRAMES, start)
    seq = []
    for _ in range(5):
        ok, im = cap.read()
        if not ok:
            raise ValueError((path, start))
        h, w = im.shape[:2]
        scale = min(1., 1920/max(h,w))
        if scale < 1:
            im = cv2.resize(im, (round(w*scale),round(h*scale)), interpolation=cv2.INTER_AREA)
        seq.append(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
    cap.release()
    a, b, out = endpoints(seq)
    target = window(seq)
    edges = [contours(im) for im in seq[1:-1]]
    for name, gpu in gpus.items():
        rgba(gpu, a, b, 4, out)
        stats = metrics(seq, target, edges, np.ascontiguousarray(out[..., :3]))
        yield [a.shape[1], a.shape[0], name, *stats[:3], sum(stats[3:6])]


def main(args):
    with (HERE/'sources.csv').open() as f:
        sources = list(csv.DictReader(f))
    args.out.mkdir(exist_ok=True, parents=True)
    with variants(args.engines, args.adapter, ['base','guard'], False) as gpus:
        for r in sources:
            key = r['id']
            path = args.clips / (key+'.mp4')
            if args.ids and key not in args.ids:
                continue
            stats, picked = scan(path, int(r['frames']))
            print(r['game'], stats[:-1], flush=True)
            rows = []
            for reason, start, mae, dx, dy, support in picked:
                for scores in evaluate(path, start, gpus):
                    rows.append([key, r['game'], start, reason, round(mae,3), round(dx,2), round(dy,2), support, *scores])
            with (args.out / (key+'.csv')).open('w',newline='') as f:
                wr = csv.writer(f, lineterminator='\n')
                wr.writerow([key, r['game'], *stats])
                wr.writerows(rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for arg in ('clips','engines','out'):
        p.add_argument(arg,type=Path)
    p.add_argument('--adapter',type=int, default=1)
    p.add_argument('--ids',nargs='+')
    cv2.setNumThreads(2)
    main(p.parse_args())
