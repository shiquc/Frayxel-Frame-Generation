"""Run automatic tile detection without passing masks to either GPU."""
import csv
import hashlib
from itertools import islice
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.bursts.scan import endpoints, frames, rgba, variants, mae
from experiments.dynamic_ui.check import BAR, TEXT, hp_read, synthetic

CASES = [('network-selection',316), ('12',560), ('5',0), ('6',232),
         ('11',104), ('13',120), ('15',144), ('20',272)]
PANEL = np.s_[300:480,1068:1252]
PORTRAIT = np.s_[156:300,:128]


def recordings(clips):
    with (Path(__file__).parents[2]/'bursts/results/clips.csv').open() as f:
        hashes = {r['clip']:r['sha256'] for r in csv.DictReader(f)}
    for name,start in CASES:
        path = clips/(name+'.mp4')
        if not path.exists():
            path = clips/'extra'/path.name
        if hashlib.sha256(path.read_bytes()).hexdigest()!=hashes[name]:
            raise ValueError(path)
        stream = frames(path)
        seq = list(islice(stream,start,start+5))
        stream.close()
        areas = {'full':np.s_[:,:]}
        if name=='network-selection':
            areas['panel'] = PANEL
        if name=='12':
            areas['portrait'] = PORTRAIT
        yield name, start, seq, areas


def controls():
    for kind in ('moving','switch','alpha'):
        seq = synthetic(4,96,(36,250,36),80,80)
        for i,im in enumerate(seq):
            x = 224+12*i if kind=='moving' else 224
            panel = im[204:300,x:x+272]
            overlay = np.full_like(panel,36)
            if kind=='moving' or i<2:
                cv2.putText(overlay,'XP +25',(16,60),0,1.4,(255,255,255),3,cv2.LINE_AA)
                cv2.circle(overlay,(228,48),24,(255,174,42),-1)
                cv2.line(overlay,(216,48),(240,48),(255,255,255),4)
            panel[:] = cv2.addWeighted(panel,0.35,overlay,0.65,0) if kind=='alpha' else overlay
        yield kind,'',seq,{'label':np.s_[196:308,216:552]}


def execute(gpus, seq, timing=None, key=None):
    a,b,out = endpoints(seq)
    n = len(seq)-1
    if timing:
        for t in range(-8,40):
            for method in list(gpus)[::-1 if t % 2 else 1]:
                ms = rgba(gpus[method],a,b,n,out)
                if t>=0:
                    if min(ms)<=0:
                        raise ValueError(ms)
                    timing.writerow([*key,t,method,*ms])
    outputs = {}
    for k,gpu in gpus.items():
        rgba(gpu,a,b,n,out)
        outputs[k] = out[:,:,:,:3].copy()
    return outputs


def report(card, gpus, samples, w, timing, folder):
    for name,start,seq,areas in samples:
        outputs = execute(gpus,seq,timing if name in ('5','6','20','network-selection') else None,
                          (card,name,start))
        for area,r in areas.items():
            views = []
            for i,target in enumerate(seq[1:-1],1):
                x,y = [im[i-1][r] for im in outputs.values()]
                diff = np.any(x!=y,axis=2)
                err = [cv2.absdiff(im,target[r]).sum(axis=2) for im in (x,y)]
                w.writerow([card,name,start,area,i,diff.size,diff.sum(),(err[0]>err[1]).sum(),
                            (err[0]<err[1]).sum(),mae(x,target[r]),mae(y,target[r])])
                if card==1 and area!='full':
                    views.append(np.hstack([target[r],x,y]))
            if views:
                cv2.imwrite(str(folder/(name+'.png')),np.vstack(views)[:,:,::-1])


def health(card,gpus,w,folder):
    views=[]
    for n in [4,6]:
        for speed in [0,96,-96]:
            for ch,color in enumerate([(250,36,36),(36,250,36)]):
                for a,b in [(80,80),(80,72),(80,40),(40,80)]:
                    seq = synthetic(n,speed,color,a,b)
                    outputs = execute(gpus,seq)
                    for i,truth in enumerate(seq[1:-1],1):
                        near = seq[0 if i*2<n else -1][TEXT]
                        for method,result in outputs.items():
                            pred = result[i-1]
                            digits = pred[TEXT]
                            read,spread,holes = hp_read(pred[BAR],ch)
                            w.writerow([card,n,speed,ch,a,b,i,method,read,
                                        abs(read-hp_read(truth[BAR],ch)[0]),spread,holes,
                                        mae(digits,truth[TEXT]),mae(digits,near),
                                        mae(digits,seq[0][TEXT]),mae(digits,seq[-1][TEXT]),
                                        (cv2.absdiff(digits,near).max(axis=2)>32).sum()])
                        if (card,n,speed,ch,a,b)==(1,4,96,1,80,40):
                            views.append(np.hstack([p[28:76,36:544] for p in
                                                    (truth,outputs['base'][i-1],outputs['trial'][i-1])]))
    if views:
        cv2.imwrite(str(folder/'digits.png'),np.vstack(views)[:,:,::-1])


def run(clips,folder,dest):
    dest.mkdir(parents=True,exist_ok=True)
    samples = [*recordings(clips),*controls()]
    with (dest/'ui.csv').open('w',newline='') as f, (dest/'hp.csv').open('w',newline='') as h, (dest/'timing.csv').open('w',newline='') as t:
        w,hp,timing = [csv.writer(stream,lineterminator='\n') for stream in (f,h,t)]
        w.writerow('card clip start area slot pixels changed better worse base_mae trial_mae'.split())
        hp.writerow('card n speed channel old new slot method read abs_error spread holes smooth_mae near_mae late_mae early_mae near_bad'.split())
        timing.writerow('card clip start round method flow_ms fusion_ms'.split())
        for card in [1,0]:
            with variants(folder,card,['base','trial'],False) as gpus:
                health(card,gpus,hp,folder)
                report(card,gpus,samples,w,timing,folder)
                print(card,flush=True)


if __name__=='__main__':
    cv2.setNumThreads(2)
    run(*map(Path,sys.argv[1:]))
