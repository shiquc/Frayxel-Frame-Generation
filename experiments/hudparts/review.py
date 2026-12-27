"""Review individual regressions and temporal stability without changing the shader."""
from collections import defaultdict
import csv
from pathlib import Path
import sys
import cv2 as cv
import numpy as np

from experiments.hudparts.run import Runner
from experiments.hudparts.summary import read, write
from experiments.stroke.check import SOURCES, BOXES, recordings, decode, save, gray

METHODS = ('base','lite','trim')


def crop(r, dest, frames, n, slot, tag):
    ref = frames[slot]
    images = [ref]+[r.render(m,frames[0],frames[n],n)[0][slot-1].copy() for m in METHODS]
    before,after = [cv.absdiff(images[i],ref).max(2) for i in (1,3)]
    bad = ((before<=8)&(after>=32)).astype('f')
    density = cv.boxFilter(bad,-1,(100,54),normalize=False,borderType=0)
    y,x = np.unravel_index(density.argmax(),density.shape)
    h,w = bad.shape
    x,y = np.clip(x,50,w-50),np.clip(y,27,h-27)
    print(tag,x,y,int(bad.sum()),flush=True)
    save(dest,tag,[im[y-27:y+27,x-50:x+50] for im in images],3)


def evaluate(work,card):
    root = work.parent
    dest = work/('review'+card)
    dest.mkdir(exist_ok=True)
    r = Runner(work,int(card),METHODS)
    try:
        cap = cv.VideoCapture(str(root/'frayxel-minecraft-081/inventory_sort_chest_storage.mp4'))
        assert cap.set(cv.CAP_PROP_POS_FRAMES,1445)
        crop(r,dest,[cv.cvtColor(cap.read()[1],cv.COLOR_BGR2RGBA) for _ in range(3)],2,1,'inv-1445')
        cap.release()
        with (dest/'high.csv').open('w',newline='') as f:
            log = csv.writer(f,lineterminator='\n')
            log.writerow('case start n slot method rgb fixed broken'.split())
            with (dest/'changes.csv').open('w',newline='') as g:
                ch = csv.writer(g,lineterminator='\n')
                ch.writerow('case start n method zone stable jumps'.split())
                for tag,file,_ in SOURCES:
                    if tag not in BOXES:
                        continue
                    frames = decode(root/file,recordings())
                    if tag=='wwe':
                        crop(r,dest,frames[74:77],2,1,'wwe-254')
                    for n in (5,6):
                        print(tag,n,flush=True)
                        for s in range(0,120,n):
                            seq = frames[s:s+n+1]
                            for m in METHODS:
                                buf,_ = r.render(m,seq[0],seq[n],n)
                                if m=='base':
                                    base = buf
                                for j,pred in enumerate(buf,1):
                                    ref = seq[j]
                                    idx = np.flatnonzero(pred.view('u4').ravel()!=base[j-1].view('u4').ravel())
                                    fixed = broken = 0
                                    if idx.size:
                                        gt = ref.reshape(-1,4)[idx]
                                        a = cv.absdiff(base[j-1].reshape(-1,4)[idx],gt).max(1)
                                        b = cv.absdiff(pred.reshape(-1,4)[idx],gt).max(1)
                                        fixed = ((a>=32)&(b<=8)).sum()
                                        broken = ((a<=8)&(b>=32)).sum()
                                    log.writerow([tag,180+s,n,j,m,int(cv.norm(pred,ref,cv.NORM_L1)),fixed,broken])
                                for key,(x,y,w,h) in BOXES[tag].items():
                                    box = np.s_[y:y+h,x:x+w]
                                    truth = np.asarray(gray([im[box] for im in seq]),np.int16)
                                    stable = np.ptp(truth,axis=0)<=16
                                    actual = np.asarray(gray([im[box] for im in [seq[0],*buf,seq[-1]]]),np.int16)
                                    jumps = np.abs(np.diff(actual-truth,axis=0))>=32
                                    ch.writerow([tag,180+s,n,m,key,n*stable.sum(),(jumps&stable).sum()])
    finally:
        r.close()


def report(work, previous, dest):
    dest.mkdir(exist_ok=True,parents=True)
    frame_rows, zone_rows = [],[]
    for card in '10':
        folder = work/('review'+card)
        for scope in ('all','other','cross','high'):
            if scope=='cross' and card=='0':
                continue
            path = folder/'high.csv' if scope=='high' else previous/(
                'cross1' if scope=='cross' else 'final'+card)/(scope+'.csv')
            grouped = defaultdict(dict)
            paths = [path]
            if card=='0' and scope in ('other','all'):
                source = previous if (previous/'test0').exists() else previous.with_name('frayxel-hudparts083b')
                paths.append(source/'test0'/(scope+'.csv'))
            for p in paths:
                for row in read(p):
                    if row['method'] not in METHODS:
                        continue
                    k = row['case'],row['start'],row['n'],row['slot']
                    vals = tuple(int(row[z]) for z in ('rgb','fixed','broken'))
                    data = grouped[row['method']]
                    if k in data and data[k]!=vals:
                        raise ValueError((k,p))
                    data[k] = vals
            ref = grouped['base']
            assert set(grouped)==set(METHODS)
            assert len(ref)==dict(all=960,other=600,cross=640,high=784)[scope]
            for method,rows in grouped.items():
                assert rows.keys()==ref.keys()
                groups = defaultdict(list)
                for key,(rgb,fixed,broken) in rows.items():
                    groups[key[0],key[2]].append((rgb,rgb-ref[key][0],fixed,broken,key))
                for (tag,n),items in groups.items():
                    worst = max(items,key=lambda x:x[1])
                    frame_rows.append([card,scope,tag,n,method,len(items),sum(a[0] for a in items),
                                       sum(a[1]<0 for a in items),sum(a[1]>0 for a in items),
                                       sum(a[2] for a in items),sum(a[3] for a in items),
                                       worst[1],worst[4][1],worst[4][3]])
        zones = defaultdict(list)
        for row in read(folder/'changes.csv'):
            zones[row['case'],row['n'],row['method'],row['zone']].append(row)
        for key,rows in zones.items():
            assert len(rows)==120//int(key[1])
            zone_rows.append([card,*key,*[sum(int(i[k]) for i in rows) for k in ('stable','jumps')]])
    write(dest,'review','card scope case n method frames rgb better worse fixed broken worst_delta start slot',frame_rows)
    write(dest,'jumps','card case n method zone stable jumps',zone_rows)


if __name__=='__main__':
    cv.setNumThreads(2)
    if sys.argv[2]=='report':
        report(Path(sys.argv[1]),Path(sys.argv[3]),Path(sys.argv[4]))
    else:
        evaluate(Path(sys.argv[1]),sys.argv[2])
