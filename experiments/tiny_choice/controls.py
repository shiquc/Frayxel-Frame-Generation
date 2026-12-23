"""Post hoc diagnostics on a fixed subset. No new training on the held-out games."""
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.tiny_choice.evaluate import (KEY,FIELDS,ROOT,split,manifest,measure,contours,
                                             window,maxerr,mix)
from experiments.tiny_choice.features import average


def equal_weights(mask):
    return mask.astype(np.float32)/np.maximum(1,mask.sum(axis=-1,keepdims=True)).astype(np.float32)


def calibrate(work):
    # Optimal single fixed mixing strength on the training blocks for weighted squared error.
    numerator = denominator = 0.
    for (clip,_,_),path in manifest(work/"1").items():
        if split(clip)!="train":
            continue
        with np.load(work/"training"/path.name) as z:
            p = equal_weights(z["mask"])
            y = z["label"]
        gram = y[:,:,:4]
        weight = 1/np.sqrt(1+gram.diagonal(axis1=1,axis2=2).max(1)/400)
        numerator += float(np.sum(np.einsum("bi,bi->b",p,y[:,:,4])*weight,dtype=np.float64))
        denominator += float(np.sum(np.einsum("bi,bij,bj->b",p,gram,p)*weight,dtype=np.float64))
    return float(np.clip(numerator/denominator,0,1))


def uniform(a,b,base,grid,extra,j,n,strength):
    h,w = base.shape[:2]
    yy,xx = np.indices((h,w),np.float32)
    views,mask = [],[]
    t = np.float32(j/n)
    def different(x,y):
        delta = cv2.absdiff(x,y)
        return average(cv2.transform(delta,np.ones((1,3),np.float32)))>0
    for g in (grid,extra):
        for v in (g[:,:,:2],-g[:,:,2:]):
            d = cv2.resize(v,None,fx=4,fy=4,interpolation=cv2.INTER_NEAREST)[:h,:w]
            x,y = d[:,:,0],d[:,:,1]
            x0,y0,x1,y1 = xx-t*x,yy-t*y,xx+(1-t)*x,yy+(1-t)*y
            bad = ((np.minimum(x0,x1)<0)|(np.minimum(y0,y1)<0)
                   |(np.maximum(x0,x1)>w-1)|(np.maximum(y0,y1)>h-1))
            rgb = cv2.addWeighted(cv2.remap(a,x0,y0,cv2.INTER_LINEAR),float(1-t),
                                  cv2.remap(b,x1,y1,cv2.INTER_LINEAR),float(t),0)
            rgb[bad] = base[bad]
            keep = different(rgb,base)
            if len(views)>=2:
                keep &= different(rgb,views[len(views)-2])
            mask.append(keep)
            views.append(rgb)
    return mix(base,views,equal_weights(np.stack(mask,axis=2))*strength)


def protect(base,pred):
    # Reduce replacement where local contrast is lost. This can also retain false contours.
    def detail(rgb):
        gray = cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
        return cv2.blur(cv2.absdiff(gray,cv2.blur(gray,(3,3))).astype(np.float32),(5,5))
    before,after = detail(base),detail(pred)
    ratio = np.clip((after+1)/(before+1),0,1)
    alpha = cv2.blur(0.65*ratio**4,(5,5))
    w = cv2.merge([alpha]*3)
    return cv2.convertScaleAbs(cv2.add(base,cv2.multiply(cv2.subtract(pred,base,dtype=cv2.CV_32F),w),
                                       dtype=cv2.CV_32F))


def evaluate(args):
    work,strength,clip,start,n,path = args
    cv2.setNumThreads(1)
    with np.load(path) as z:
        seq,base,grid,bank = [z[k] for k in ("frames","base","grid","extra")]
    pred = np.load(work/"pred"/(path.stem+".npy"))
    extra = [uniform(seq[0],seq[-1],im,grid,bank,j,n,strength) for j,im in enumerate(base,1)]
    guarded = [protect(x,y) for x,y in zip(base,pred)]
    targets = window(seq)
    edge = [contours(im) for im in seq[1:-1]]
    ends = cv2.absdiff(*(cv2.cvtColor(z,cv2.COLOR_RGB2GRAY) for z in (seq[0],seq[-1])))
    band = [cv2.bitwise_and(b,cv2.compare(ends,24,cv2.CMP_GT)) for _,b in edge]
    errors = [(maxerr(ref,im),im) for ref,im in zip(seq[1:-1],base)]
    return [[1,split(clip),clip,start,n,name,*measure(seq,out,edge,band,targets,errors)]
            for name,out in (("uniform",extra),("guard",guarded))]


if __name__=="__main__":
    work = Path(sys.argv[1]).resolve()
    if ROOT in (work,*work.parents):
        raise ValueError(work)
    strength = calibrate(work)
    files = [(work,strength,c,s,n,path) for (c,s,n),path in manifest(work/"1").items()
             if split(c)=="test" or (split(c)=="hd" and s in (68,188,240,268,272))]
    with (work/"controls.csv").open("w",newline="",buffering=1) as file, ProcessPoolExecutor(2) as pool:
        w = csv.writer(file,lineterminator="\n")
        w.writerow((KEY+" method "+FIELDS+" calibration").split())
        for rows in pool.map(evaluate,files):
            for row in rows:
                w.writerow([*row,strength])
