"""Targeted regressions, controls and visual comparisons. No feedback to the shader."""
from pathlib import Path
import csv
import sys

import cv2 as cv
import numpy as np

from experiments.hud.evaluate import scene
from experiments.hudparts.run import Runner, footage
from experiments.stroke.check import save, SOURCES, recordings, decode


def audit(r, methods, root, out):
    rng = np.random.default_rng(5)
    for h,w in [(721,1281),(540,960)]:
        raw = rng.integers(0,256,(h,w,4),dtype=np.uint8)
        raw[:,:,3] = 255
        black = np.zeros_like(raw)
        black[:,:,3] = 255
        white = np.full_like(raw,255)
        for m in methods:
            for n in [2,3,4]:
                assert np.all(r.render(m,raw,raw,n)[0]==raw)
                for j,im in enumerate(r.render(m,black,white,n)[0],1):
                    assert np.array_equal(im,black if 2*j<=n else white)
    print('identity and cut OK',flush=True)
    with (out/'fence.csv').open('w',newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        log.writerow('seed shift n slot method pixels bad'.split())
        for seed in range(2):
            for shift in (24,96,-96):
                for n in (2,4):
                    seq = []
                    for frame in scene(seed,shift,n)[0]:
                        patch = frame[120:180]
                        patch[np.all(patch==[255,40,10],axis=2)] = 205
                        seq.append(cv.cvtColor(frame,cv.COLOR_RGB2RGBA))
                    box = np.s_[124:176,150:1770,:3]
                    mask = np.all(seq[0][box]==205,axis=2)
                    for m in methods:
                        for j,pic in enumerate(r.render(m,seq[0],seq[-1],n)[0],1):
                            err = cv.absdiff(pic[box],seq[j][box]).max(2)
                            log.writerow([seed,shift,n,j,m,mask.sum(),(mask & (err>32)).sum()])
    with (out/'risk.csv').open('w',newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        log.writerow('case start n slot method fixed broken'.split())
        for tag,s,n,j in [('wwe',288,4,2),('gow',190,2,1),('wwe',254,2,1),('wwe',252,4,2),
                           ('hunter',180,4,2),('lum',308,3,1),('icon24',0,3,1)]:
            if tag=='lum' or tag=='icon24':
                seq = next(q for k,i,_,q,_ in footage(root,'match' if tag=='lum' else 'icons')
                           if s==i and (k==tag or k=='match'))
            else:
                path = next(f for k,f,_ in SOURCES if k==tag)
                seq = decode(root/path,recordings())[s-180:s-179+n]
            ref = seq[j]
            imgs = {m:r.render(m,seq[0],seq[-1],n)[0][j-1].copy() for m in methods}
            old = cv.absdiff(imgs['base'],ref).max(2)
            for m,pic in imgs.items():
                err = cv.absdiff(pic,ref).max(2)
                bad = (old<=8)&(err>=32)
                log.writerow([tag,s,n,j,m,((old>=32)&(err<=8)).sum(),bad.sum()])
                focus = 'direct' if s==254 and 'direct' in imgs else methods[1]
                if m==focus:
                    score = cv.boxFilter(bad.astype('f'),-1,(120,60),normalize=False,borderType=0)
                    y,x = np.unravel_index(score.argmax(),score.shape)
                    x,y = np.clip(x,60,ref.shape[1]-60),np.clip(y,30,ref.shape[0]-30)
            box = {308:(500,650,280,70),252:(104,940,124,30),180:(1556,149,240,26),0:(305,176,100,70)}
            x,y,w,h = box.get(s,(x-60,y-30,120,60))
            for variant in methods[2:]:
                panels = [im[y:y+h,x:x+w] for im in (ref,imgs['base'],imgs[methods[1]],imgs[variant])]
                save(out,tag+'-'+str(s)+'-'+variant,panels,1 if w>180 else 2)


if __name__=='__main__':
    work = Path(sys.argv[1])
    out = work/sys.argv[2]
    out.mkdir(exist_ok=True)
    methods = sys.argv[4:]
    r = Runner(work,int(sys.argv[3]),methods)
    try:
        audit(r,methods,work.parent,out)
    finally:
        r.close()
