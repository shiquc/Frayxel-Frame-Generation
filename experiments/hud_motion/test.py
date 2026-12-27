"""Compare against the stock D3D12 path, verified against the released DLL."""
from pathlib import Path
import csv
import sys

import cv2 as cv
import numpy as np

from experiments.hudparts.run import Runner, timing
from experiments.hudparts.compare081 import samples, detail
from experiments.hudparts.summary import read
from experiments.hudparts.audit import audit
from experiments.panel.cells import regions
from experiments.hud_motion.build import MODES


class Trial(Runner):
    valid = {'base',*MODES}


def compare(r,work,archive,dest,scope,card,methods):
    raw = 'match' if scope=='cells' else scope
    masks = regions() if scope=='cells' else {}
    prior = {(v['case'],int(v['start']),int(v['n']),int(v['slot']),v['method']):v
             for v in read(archive/str(card)/(raw+'.csv'))}
    shots = {('14',480,2,1):(1554,125), ('6',120,2,1):(144,34), ('inv',1445,2,1):(790,102),
             ('inv',1382,4,3):(726,183), ('pvp',2421,2,1):(717,288),('pvp',13739,2,1):(122,617),
             ('wwe',254,2,1):(1504,574), ('wwe',252,4,2):(104,932), ('match',296,3,1):(655,667),
             ('hunter',186,2,1):(1708,123),('9',624,2,1):(955,530)}
    with (dest/(scope+'.csv')).open('x',newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        zones = 'strip bar aim board chat name quest hp title lock jack skill buttons'.split()
        fields = 'case start n slot method'.split()
        log.writerow(fields+(list(masks) if masks else 'sse l1 changed fixed broken'.split()+zones))
        last = None
        for tag,start,n,seq,boxes in samples(work.parent,raw):
            if tag!=last:
                print(scope,tag,flush=True)
                last=tag
            outputs = {m:r.render(m,seq[0],seq[n],n)[0] for m in methods}
            for j,ref in enumerate(seq[1:-1],1):
                key = tag,start,n,j
                orig = outputs['base'][j-1]
                sse0 = round(cv.norm(orig,ref,cv.NORM_L2SQR))
                l10 = int(cv.norm(orig,ref,cv.NORM_L1))
                for m,buf in outputs.items():
                    im = buf[j-1]
                    if masks:
                        x,y,w,h = boxes['bar']
                        err = cv.absdiff(im[y:y+h,x:x+w],ref[y:y+h,x:x+w])
                        values = {k:int(err[mask].sum()) for k,mask in masks.items()}
                        if m in ('base','lite'):
                            old = prior[(*key,'081' if m=='base' else m)]
                            assert all(int(old[k])==val for k,val in values.items())
                        log.writerow([*key,m,*values.values()])
                        continue
                    sse,l1 = sse0,l10
                    changed=fixed=broken=0
                    if m!='base':
                        idx = np.flatnonzero(im.view('u4').ravel()!=orig.view('u4').ravel())
                        changed = idx.size
                        if changed:
                            gt = ref.reshape(-1,4)[idx]
                            a = cv.absdiff(orig.reshape(-1,4)[idx],gt)
                            b = cv.absdiff(im.reshape(-1,4)[idx],gt)
                            sse += round(cv.norm(b,cv.NORM_L2SQR)-cv.norm(a,cv.NORM_L2SQR))
                            l1 += int(b.sum())-int(a.sum())
                            fixed = ((a.max(1)>=32)&(b.max(1)<=8)).sum()
                            broken = ((a.max(1)<=8)&(b.max(1)>=32)).sum()
                    area = {k:int(cv.norm(im[y:y+h,x:x+w],ref[y:y+h,x:x+w],cv.NORM_L1))
                            for k,(x,y,w,h) in boxes.items()}
                    if m in ('base','lite'):
                        old = prior[(*key,'081' if m=='base' else m)]
                        for field,val in dict(sse=sse,l1=l1,changed=changed,fixed=fixed,broken=broken,**area).items():
                            if int(old[field])!=val:
                                raise ValueError((key,m,field,old[field],val))
                    log.writerow([*key,m,sse,l1,changed,fixed,broken,*[area.get(k,'') for k in zones]])
                if key in shots and card==1 and not masks:
                    x,y=shots[key]
                    for m in methods[2:]:
                        detail(dest,f'{scope}-{tag}-{start}-{m}',
                               [ref,orig,outputs['lite'][j-1],outputs[m][j-1]],x,y,88,46,3)
            f.flush()


if __name__=='__main__':
    cv.setNumThreads(2)
    work,archive = map(Path,sys.argv[1:3])
    card = int(sys.argv[3])
    dest = work/(sys.argv[4]+str(card))
    dest.mkdir(exist_ok=True)
    methods = ['base','lite',*sys.argv[6:]]
    for m in methods[1:]:
        if m not in MODES or not (work/'build/experiments/native_sdr/shaders'/(m+'_single.dxil')).is_file():
            raise ValueError(f'{m} is missing from this build')
    runner=Trial(work,card,methods)
    try:
        for scope in sys.argv[5].split(','):
            if scope=='controls':
                audit(runner,methods,work.parent,dest)
            elif scope.startswith('time'):
                timing(runner,work.parent,methods,dest/(scope+'.csv'),int(scope[4:]))
            else:
                compare(runner,work,archive,dest,scope,card,methods)
    finally:
        runner.close()
