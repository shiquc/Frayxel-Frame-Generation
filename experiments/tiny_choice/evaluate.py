"""Fixed held-out evaluations. RGB truth is touched only after generating each prediction."""
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import sys
from time import perf_counter

import cv2
import numpy as np

from experiments.motion_regions.check import FOCUS, contours, metrics, window, maxerr
from experiments.tiny_choice.cache import ROOT, split
from experiments.tiny_choice.dataset import manifest
from experiments.tiny_choice.features import hypotheses, SIDE
from experiments.tiny_choice.model import RUNS, load, predict

KEY = "adapter split clip start n"
FIELDS = "sse l1 edge_l1 extra missing temporal bad recover harm changed seam within"
NAMES = ("base",*RUNS,"hard")


def mix(base,views,p):
    weight = 1-p.sum(axis=2)
    if np.min(weight)<-1e-5 or not np.isfinite(p).all():
        raise ValueError("invalid weights")
    h,w = base.shape[:2]
    def scale(img,x):
        expanded = cv2.resize(x,None,fx=SIDE,fy=SIDE,interpolation=cv2.INTER_NEAREST)[:h,:w]
        return cv2.multiply(img,cv2.merge([expanded]*3),dtype=cv2.CV_32F)
    out = scale(base,weight)
    for i in range(p.shape[2]):
        out += scale(views[i],p[:,:,i])
    return cv2.convertScaleAbs(out)


def hard(p):
    weight = np.concatenate([1-p.sum(axis=2,keepdims=True),p],axis=2)
    return (weight.argmax(axis=2,keepdims=True)==np.arange(1,p.shape[2]+1)).astype(np.float32)


def boundary_error(im,ref):
    # Difference in signed RGB residual across block boundaries and adjacent non-boundaries.
    e = cv2.subtract(im,ref,dtype=cv2.CV_16S)
    total = np.zeros(2,dtype=np.int64)
    for axis in (0,1):
        view = e.swapaxes(0,axis)
        i = np.arange(SIDE,len(view)-1,SIDE)
        total[0] += np.abs(view[i]-view[i-1]).sum()
        total[1] += np.abs(view[i+1]-view[i]).sum()
    return total


def measure(truth,result,edge,band,targets,errors):
    stat = metrics(truth,targets,edge,result)
    l1=edge_l1=bad=harm=recover=changed=0
    seam = np.zeros(2,dtype=np.int64)
    for j,im in enumerate(result):
        ref = truth[j+1]
        residual = cv2.absdiff(im,ref)
        l1 += int(sum(cv2.sumElems(residual)))
        edge_l1 += int(sum(cv2.sumElems(cv2.copyTo(residual,band[j]))))
        err = maxerr(im,ref)
        bad += int((err>32).sum())
        old,original = errors[j]
        recover += int(((old>32)&(err<=16)).sum())
        harm += int(((old<=16)&(err>32)).sum())
        changed += cv2.countNonZero(maxerr(im,original))
        seam += boundary_error(im,ref)
    return [stat[0],l1,edge_l1,*stat[1:3],sum(stat[3:6]),bad,recover,harm,changed,*seam]


def evaluate(args):
    work,card,clip,start,n,path = args
    cv2.setNumThreads(1)
    key = [card,split(clip),clip,start,n]
    with np.load(path) as z:
        seq,base,grid,bank = [z[k] for k in ("frames","base","grid","extra")]
    models = {k:load(work/(k+".npz")) for k in RUNS}
    results = {k:[] for k in NAMES}
    results["base"] = base
    perf = []
    for j,im in enumerate(base,1):
        begin = perf_counter()
        views,x,mask = hypotheses(seq[0],seq[-1],im,grid,bank,j,n)
        ready = perf_counter()
        for name,net in models.items():
            p = predict(net,x,mask)
            inferred = perf_counter()
            rgb = mix(im,views,p)
            if name=="context":
                end = perf_counter()
                perf.append([*key,start+j,len(p)*p.shape[1],float(p.sum(2).mean()),
                             float(p[:,:,2:].sum(2).mean()),1000*(ready-begin),
                             1000*(inferred-ready),1000*(end-inferred)])
                results["hard"].append(mix(im,views,hard(p)))
            results[name].append(rgb)
    if card==1:
        np.save(work/"pred"/(path.stem+".npy"),np.stack(results["context"]))
    edge = [contours(im) for im in seq[1:-1]]
    targets = window(seq)
    ends = cv2.absdiff(*(cv2.cvtColor(z,cv2.COLOR_RGB2GRAY) for z in (seq[0],seq[-1])))
    band = [cv2.bitwise_and(b,cv2.compare(ends,24,cv2.CMP_GT)) for _,b in edge]
    errors = [(maxerr(ref,im),im) for ref,im in zip(seq[1:-1],base)]
    quality,roi = [],[]
    for name in NAMES:
        result = results[name]
        quality.append([*key,name,*measure(seq,result,edge,band,targets,errors)])
        for region,(x,y,w,h) in FOCUS.get((clip,start,n),{}).items():
            crop = np.s_[y:y+h,x:x+w]
            for j,im in enumerate(result,1):
                ref = seq[j][crop]
                roi.append([*key,name,region,start+j,x,y,w,h,int(cv2.norm(im[crop],ref,cv2.NORM_L1)),
                            int((maxerr(im[crop],ref)>32).sum())])
    return quality,roi,perf


def tasks(work):
    for card in (1,0):
        for (clip,start,n),file in manifest(work/str(card)).items():
            if split(clip)!="train":
                yield work,card,clip,start,n,file


if __name__=="__main__":
    from contextlib import ExitStack
    work = Path(sys.argv[1]).resolve()
    if ROOT in (work,*work.parents):
        raise ValueError(work)
    (work/"pred").mkdir(exist_ok=True)
    with ExitStack() as stack, ProcessPoolExecutor(3) as pool:
        writers = []
        for name,columns in [("quality","method "+FIELDS),("regions","method region frame x y w h l1 bad"),
                             ("profile","frame blocks mix secondary features_ms network_ms blend_ms")]:
            f = stack.enter_context((work/(name+".csv")).open("w",newline="",buffering=1))
            writers.append(csv.writer(f,lineterminator="\n"))
            writers[-1].writerow((KEY+" "+columns).split())
        for rows in pool.map(evaluate,tasks(work)):
            for w,data in zip(writers,rows):
                w.writerows(data)
