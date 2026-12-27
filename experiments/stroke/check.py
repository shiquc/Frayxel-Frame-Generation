"""Registered footage only. All coordinates are evaluation-only."""
import csv
from pathlib import Path
import sys

import cv2 as cv
import numpy as np

from experiments.history.evaluate import SOURCES
from experiments.side11.bench import variants, rgba
from experiments.ui_flicker.check import BOXES, decode, recordings
from experiments.ui_flicker.measure import gray

BOX = {
    'aim': (632,352,16,16), 'strip': (518,666,244,18), 'bar': (518,690,244,30),
    'board': (1153,216,126,210), 'chat': (2,604,424,62),
}


def windows(root, scope):
    ledger = root/'frayxel-minecraft-081'
    if scope == 'adj':
        v = cv.VideoCapture(str(ledger/'lumberjack_starter.mp4'))
        for first,k in [(170,'aim'),(290,'strip')]:
            v.set(1,first)
            a = cv.cvtColor(v.read()[1],cv.COLOR_BGR2RGBA)
            for i in range(first,first+50):
                b = cv.cvtColor(v.read()[1],cv.COLOR_BGR2RGBA)
                yield 'adj',i,2,[a,b],{j:BOX[j] for j in ([k] if k=='aim' else [k,'bar'])}
                a = b
        v.release()
        return
    if scope == 'other':
        for tag,name,_ in SOURCES:
            if tag not in BOXES:
                continue
            frames = decode(root/name,recordings())
            for n in (2,4):
                for s in range(0,120,n):
                    yield tag,180+s,n,frames[s:s+n+1],BOXES[tag]
            del frames
        return
    for f in sorted(ledger.glob('*.mp4')):
        tag = f.stem[:3]
        v = cv.VideoCapture(str(f))
        starts = np.linspace(10,int(v.get(7))-10,80,dtype=int)
        if scope == 'quick':
            starts = dict(lum=[189,308,368,1681],inv=[883,1632],pvp=[2607,4091,8544])[tag]
        for s in starts:
            v.set(1,int(s))
            seq = [cv.cvtColor(v.read()[1],cv.COLOR_BGR2RGBA) for _ in range(5)]
            for n in (2,4):
                yield tag,s,n,seq[:n+1],BOX if tag=='pvp' else dict(list(BOX.items())[:3])
        v.release()


def save(dest,key,panels,z):
    row = np.hstack([cv.cvtColor(p,cv.COLOR_RGBA2BGR) for p in panels])
    cv.imwrite(str(dest/(key+'.png')), cv.resize(row,None,fx=z,fy=z,interpolation=cv.INTER_NEAREST))


def test(work,dest,scope,card,names):
    dest.mkdir(parents=True,exist_ok=True)
    fields = 'tag start n slot method mae_sum changed fixed broken'.split()
    with variants(work,card,names,False) as g, (dest/f'{scope}-{card}.csv').open('w',newline='',buffering=1) as f:
        log = csv.writer(f,lineterminator='\n')
        log.writerow(fields+['region','stable','bad','roi_sum'])
        last = None
        for tag,s,n,seq,boxes in windows(work.parent,scope):
            if last != tag:
                print(g['base'].adapter,tag,flush=True)
                last = tag
                for gpu in g.values():
                    tmp = np.empty((n-1,*seq[0].shape),np.uint8)
                    rgba(gpu,seq[0],seq[0],n,tmp)
                    assert np.all(tmp==seq[0])
            out = {k:np.empty((n-1,*seq[0].shape),np.uint8) for k in names}
            for m in names:
                rgba(g[m],seq[0],seq[-1],n,out[m])
            real = gray(seq)
            for j in range(1,n):
                ref = seq[j] if scope!='adj' else None
                crops = {}
                for k,(x,y,w,h) in boxes.items():
                    r = np.s_[y:y+h,x:x+w]
                    low,high = real[:,r[0],r[1]].min(0),real[:,r[0],r[1]].max(0)
                    crops[k] = r, low, high
                for m in names:
                    b = out[m][j-1]
                    d = cv.cvtColor(b,cv.COLOR_RGBA2GRAY).astype(np.int16)
                    changed = np.flatnonzero(b.view('u4').ravel()!=out['base'][j-1].view('u4').ravel())
                    fixed = broken = total = ''
                    if ref is not None:
                        total = int(cv.norm(b,ref,cv.NORM_L1))
                        def error(t):
                            return cv.absdiff(t.reshape(-1,4)[changed],ref.reshape(-1,4)[changed]).max(1)
                        fixed = broken = 0
                        if changed.size:
                            old,new = error(out['base'][j-1]),error(b)
                            fixed = int(((old>=32)&(new<=8)).sum())
                            broken = int(((new>=32)&(old<=8)).sum())
                    for k,(r,lo,hi) in crops.items():
                        valid = (hi-lo)<=16
                        if ref is None:
                            diff = np.maximum(lo-d[r],d[r]-hi)
                        else:
                            diff = abs(real[j][r]-d[r])
                        log.writerow([tag,s,n,j,m,total,changed.size,fixed,broken,k,valid.sum(),
                                      (valid & (diff>=32)).sum(),diff.sum() if ref is not None else ''])
                if (tag,s,n,j) in [('adj',188,2,1),('adj',333,2,1),('lum',308,2,1),
                                   ('pvp',4091,2,1),('pvp',2607,2,1),('inv',1632,4,3),
                                   ('hunter',182,2,1),('gow',206,2,1)]:
                    box,scale = {'adj':((616,336,48,48),5) if s==188 else ((516,662,248,58),1),
                                 'lum':((516,662,248,58),1),'inv':((616,336,48,48),5),
                                 'pvp':(BOX['board'],2) if s==4091 else ((0,597,270,73),1),
                                 'hunter':(BOXES['hunter']['quest'],1),'gow':(BOXES['gow']['hp'],1)}[tag]
                    x,y,w,h = box
                    panels = [seq[0] if ref is None else ref]+[out[m][j-1] for m in names]
                    if ref is None:
                        panels.append(seq[-1])
                    save(dest,f'{tag}-{s}-{card}',[p[y:y+h,x:x+w] for p in panels],scale)


if __name__=='__main__':
    cv.setNumThreads(2)
    test(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],int(sys.argv[4]),['base',*sys.argv[5:]])
