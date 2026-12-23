"""Training-only cache of 8x8 input features and quadratic RGB error coefficients."""
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.tiny_choice.cache import ROOT, split
from experiments.tiny_choice.features import hypotheses, average


def manifest(folder):
    with (folder/"manifest.csv").open() as f:
        rows = list(csv.DictReader(f))
    paths = {}
    for r in rows:
        clip,start,n = r["clip"],int(r["start"]),int(r["n"])
        if r["split"] != split(clip):
            raise ValueError(r)
        paths[clip,start,n] = folder/f"{clip}_{start}_{n}.npz"
    return paths


def coefficients(images,base,ref):
    # d = candidate - base. MSE change = w'Gw - 2w'b. Labels never enter inference.
    d = [cv2.subtract(im,base,dtype=cv2.CV_32F) for im in [*images,ref]]
    def inner(a,b):
        return cv2.transform(average(cv2.multiply(d[a],d[b])),np.ones((1,3),np.float32)/3)
    out = np.empty((*average(base).shape[:2],4,5), np.float32)
    for i in range(4):
        for j in range(i,5):
            out[:,:,i,j] = inner(i,j)
            if j < 4:
                out[:,:,j,i] = out[:,:,i,j]
    return out


def export(args):
    path,seed,folder = args
    cv2.setNumThreads(1)
    rng = np.random.default_rng(seed)
    with np.load(path) as z:
        seq,base,grid,bank = [z[k] for k in ("frames","base","grid","extra")]
    blocks = []
    for j,im in enumerate(base,1):
        views,x,mask = hypotheses(seq[0],seq[-1],im,grid,bank,j,len(seq)-1)
        label = coefficients(views,im,seq[j])
        active = np.flatnonzero(mask.any(axis=2))
        pick = rng.choice(active,size=min(3072,len(active)),replace=False)
        blocks.append([v.reshape(-1,*v.shape[2:])[pick] for v in (x,mask,label)])
    X,M,Y = [np.concatenate(items) for items in zip(*blocks)]
    np.savez(folder/path.name, x=X,mask=M,label=Y)
    return path.stem, len(X)


if __name__ == "__main__":
    work = Path(sys.argv[1]).resolve()
    if ROOT in (work,*work.parents):
        raise ValueError(work)
    folder = work/"training"
    folder.mkdir(exist_ok=True)
    files = [path for (clip,_,_),path in manifest(work/"1").items() if split(clip)=="train"]
    if len(files)!=36:
        raise ValueError("Training split changed")
    with ProcessPoolExecutor(3) as pool:
        for name,count in pool.map(export,[(p,2680+i,folder) for i,p in enumerate(files)]):
            print(name,count,flush=True)
