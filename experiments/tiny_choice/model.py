"""Tiny shared candidate scorer. Only NumPy is needed to train and evaluate it."""
import csv
from pathlib import Path
import sys

import numpy as np

from experiments.tiny_choice.cache import ROOT, split
from experiments.tiny_choice.dataset import manifest
from experiments.tiny_choice.features import LOCAL

RUNS = {"context":(751,29,4),"repeat":(752,29,4),"local":(751,LOCAL,4),"primary":(751,29,2)}


def forward(x,mask,weights):
    w,b,v,c,u,f = weights
    a = np.maximum(0,x @ w + b)
    h = np.maximum(0,a @ v + c)
    logits = (h @ u + f).reshape(mask.shape)
    scores = np.where(mask,logits,-1e6)
    peak = np.maximum(0,scores.max(axis=1,keepdims=True))
    p = np.exp(scores-peak)
    p /= np.exp(-peak) + p.sum(axis=1,keepdims=True)
    return p, a, h


def normalize(x,mean,scale):
    return np.clip((x-mean)/scale,-5,5)


def load(path):
    with np.load(path) as z:
        return (int(z["count"]), z["mean"], z["scale"], [z[f"w{i}"] for i in range(6)])


def predict(model,features,valid):
    count,mean,scale,weights = model
    x = normalize(features[:,:,:count,:len(mean)],mean,scale)
    p,_,_ = forward(x.reshape(-1,len(mean)),valid[:,:,:count].reshape(-1,count),weights)
    return p.reshape(*features.shape[:2],count)


def train(name,data,out,log):
    seed,dims,count = RUNS[name]
    rng = np.random.default_rng(seed)
    x,m,label = data
    use = m[:,:count].any(1)
    x = x[use,:count,:dims].copy()
    m = m[use,:count]
    label = label[use,:count,:]
    stats = x[m]
    mean = stats.mean(axis=0,dtype=np.float64).astype(np.float32)
    scale = np.maximum(stats.std(axis=0,dtype=np.float64).astype(np.float32),0.05)
    del stats
    x = normalize(x,mean,scale)
    def layer(a,b):
        return [rng.normal(0,(2/a)**0.5,(a,b)).astype(np.float32),np.zeros(b,np.float32)]
    params = [*layer(dims,16), *layer(16,8), *layer(8,1)]
    params[-1][:] = -1.7
    params[-2] *= 0.25
    first,second = [[np.zeros_like(p) for p in params] for _ in range(2)]
    batch,steps = 512,1800
    for step in range(1,steps+1):
        idx = rng.integers(0,len(x),batch)
        xx = x[idx].reshape(-1,dims)
        w,b,v,c,u,f = params
        p,a,h = forward(xx,m[idx],params)
        gram = label[idx,:,:count]
        target = label[idx,:,4]
        proj = np.einsum("bij,bj->bi",gram,p)
        # Temper a few extreme blocks while still penalizing severe regressions.
        denom = np.sqrt(1+gram.diagonal(axis1=1,axis2=2).max(1,keepdims=True)/400)
        grad = (proj-target)/(denom*batch)
        dz = (p*(grad-(p*grad).sum(1,keepdims=True))).reshape(-1,1)
        dh = (dz @ u.T) * (h>0)
        da = (dh @ v.T) * (a>0)
        grads = [xx.T @ da,da.sum(0),a.T @ dh,dh.sum(0),h.T @ dz,dz.sum(0)]
        rate = 0.003 if step<=1350 else 0.0008
        for param,g,ma,va in zip(params,grads,first,second):
            ma *= 0.9
            ma += 0.1*g
            va *= 0.999
            va += 0.001*g*g
            param -= rate*np.sqrt(1-0.999**step)/(1-0.9**step)*ma/(np.sqrt(va)+1e-7)
        if step==1 or step%100==0:
            loss = ((p*(proj-2*target)).sum(1,keepdims=True)/denom).mean()
            log.writerow([name,seed,dims,count,sum(v.size for v in params),len(x),step,float(loss)])
    if not all(np.isfinite(v).all() for v in params):
        raise ValueError(name)
    np.savez(out/(name+".npz"),count=count,mean=mean,scale=scale,**{f"w{i}":v for i,v in enumerate(params)})
    print(name,len(x),sum(v.size for v in params),flush=True)


if __name__ == "__main__":
    work = Path(sys.argv[1]).resolve()
    if ROOT in (work,*work.parents):
        raise ValueError(work)
    files = [work/"training"/path.name for (clip,start,n),path in manifest(work/"1").items()
             if split(clip)=="train"]
    if len(files)!=36:
        raise ValueError("Training split changed")
    rows = []
    for file in files:
        with np.load(file) as z:
            rows.append([z[key] for key in ("x","mask","label")])
    data = [np.concatenate(parts) for parts in zip(*rows)]
    del rows
    with (work/"training.csv").open("w",newline="") as file:
        writer = csv.writer(file,lineterminator="\n")
        writer.writerow("method seed dims candidates parameters blocks step batch_weighted_delta".split())
        for name in RUNS:
            train(name,data,work,writer)
