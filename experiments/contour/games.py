"""Frozen cross-game windows. Record gains and regressions without tuning on them."""
from collections import Counter
import csv
import hashlib
from pathlib import Path
import sys

import cv2 as cv
import numpy as np

from experiments.stroke.check import rgba, variants, save

ROOT = Path(__file__).resolve().parents[2]


def sequences(row):
    clip = ROOT/'runs/showcase_dev5'/('top10'+row['file'])
    with clip.open('rb') as f:
        digest = hashlib.sha256()
        for block in iter(lambda: f.read(1 << 20), b''):
            digest.update(block)
    if digest.hexdigest() != row['sha256']:
        raise ValueError(clip)
    video = cv.VideoCapture(str(clip))
    pos = 0
    if clip.suffix == '.mp4':
        pos = int(row['first'])
        if not video.set(cv.CAP_PROP_POS_FRAMES, pos):
            raise ValueError(clip)
    for i in range(16):
        start = int(row['first'])+i*int(row['step'])
        while pos < start:
            if not video.grab():
                raise EOFError(clip)
            pos += 1
        frames = [cv.cvtColor(video.read()[1], cv.COLOR_BGR2RGBA) for _ in range(5)]
        pos += 5
        yield start, frames
    video.release()


def test(work, out, names):
    cv.setNumThreads(2)
    out.mkdir(exist_ok=True, parents=True)
    with (ROOT/'experiments/showcase080/results/sources.csv').open(encoding='utf-8-sig') as f:
        clips = list(csv.DictReader(f))
    with variants(work, 1, names, False) as devices, (out/'games.csv').open('w',newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        log.writerow('id start n slot method abs_rgb changed fixed broken'.split())
        for row in clips:
            print(row['id'], flush=True)
            worst = Counter()
            for s, seq in sequences(row):
                for n in (2,4):
                    buf = np.empty((n-1,*seq[0].shape),np.uint8)
                    for m, gpu in devices.items():
                        rgba(gpu,seq[0],seq[n],n,buf)
                        if m == 'base':
                            base = buf.copy()
                        for j,pred in enumerate(buf,1):
                            ref = seq[j]
                            idx = np.flatnonzero(pred.view('u4').ravel()!=base[j-1].view('u4').ravel())
                            fixed = broken = 0
                            if idx.size:
                                truth = ref.reshape(-1,4)[idx]
                                old = cv.absdiff(base[j-1].reshape(-1,4)[idx],truth).max(1)
                                new = cv.absdiff(pred.reshape(-1,4)[idx],truth).max(1)
                                fixed = int(((old>=32)&(new<=8)).sum())
                                bad = (new>=32)&(old<=8)
                                broken = int(bad.sum())
                                if broken > worst[m]:
                                    worst[m] = broken
                                    h,w = pred.shape[:2]
                                    mask = np.zeros((h,w),np.float32)
                                    mask.flat[idx[bad]] = 1
                                    score = cv.boxFilter(mask,-1,(120,60),normalize=False,borderType=0)
                                    y,x = np.unravel_index(score.argmax(),score.shape)
                                    y,x = np.clip(y,30,h-30),np.clip(x,60,w-60)
                                    save(out, f"{row['id']}-{m}-{s}-{n}-{j}",
                                         [a[y-30:y+30,x-60:x+60] for a in (ref,base[j-1],pred)],2)
                            log.writerow([row['id'],s,n,j,m,int(cv.norm(pred,ref,cv.NORM_L1)),idx.size,fixed,broken])
            f.flush()


if __name__ == '__main__':
    test(Path(sys.argv[1]),Path(sys.argv[2]),['base',*sys.argv[3:]])
