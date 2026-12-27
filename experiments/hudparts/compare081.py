"""Pair released D3D12 SDR with the two lightweight candidates on registered windows."""
import csv
from pathlib import Path
import sys
import cv2 as cv
import numpy as np

from experiments.hudparts.build import ROOT
from experiments.hudparts.run import Runner, footage
from experiments.hudparts.release import Official
from experiments.hudparts.summary import read
from experiments.panel.cells import regions
from experiments.stroke.check import save, SOURCES, BOXES, decode, recordings


def historical():
    return {(r['clip'],int(r['start']),int(r['n']),int(r['card'])):int(r['standard_sse'])
            for r in read(ROOT/'docs/benchmarks/balanced/results/quality.csv')
            if r['api']=='d3d12' and r['mode']=='0' and r['clip'] not in ('hdr','size')}


def samples(root,scope):
    if scope=='index':
        from experiments.pan_luma.real import clips
        subset = {(c,s) for c,s,n,card in historical()}
        assert len(subset)==26
        for c,s,seq in clips(root,ROOT/'experiments/pan_luma/results',subset):
            for n in (2,4):
                yield c,s,n,seq[:n+1],{}
    elif scope=='high':
        for tag,file,_ in SOURCES:
            if tag in BOXES:
                frames = decode(root/file,recordings())
                for n in (5,6):
                    for i in range(0,120,n):
                        yield tag,180+i,n,frames[i:i+n+1],BOXES[tag]
    else:
        yield from footage(root,scope)


def detail(out,key,images,x,y,w,h,z):
    save(out,key,[p[y:y+h,x:x+w] for p in images],z)


def compare(release,runner,folder,root,scope,card):
    masks = regions()
    archive = historical()
    last = None
    worst = {}
    with (folder/(scope+'.csv')).open('x',newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        zones = 'strip bar aim board chat name quest hp title lock jack skill buttons rim glass'.split()
        log.writerow('case start n slot method pixels sse l1 changed fixed broken'.split()+zones)
        for tag,s,n,seq,boxes in samples(root,scope):
            if last!=tag:
                print(scope,tag,flush=True)
                last = tag
            release.start(seq[0],seq[-1],n)
            trial = {m:runner.render(m,seq[0],seq[-1],n)[0] for m in ('base','lite','trim')}
            baseline = release.finish()
            batch = 0
            for j,ref in enumerate(seq[1:-1],1):
                orig = baseline[j-1]
                assert np.array_equal(orig,trial['base'][j-1]),(scope,tag,s,n,j,'release parity')
                h,w = ref.shape[:2]
                sse0 = round(cv.norm(orig,ref,cv.NORM_L2SQR))
                l10 = round(cv.norm(orig,ref,cv.NORM_L1))
                batch += sse0
                images = [ref,orig,trial['lite'][j-1],trial['trim'][j-1]]
                if card==1 and (tag,s,n,j) in [('wwe',252,4,2),('match',308,3,1),('hunter',180,4,2)]:
                    cfg = {'wwe':(104,940,124,30,2),'match':(500,650,280,70,1),'hunter':(1556,149,240,26,1)}
                    detail(folder,tag+'-hud',images,*cfg[tag])
                for m,pic in zip(('081','lite','trim'),images[1:]):
                    idx = np.flatnonzero(orig.view('u4').ravel()!=pic.view('u4').ravel()) if m!='081' else np.empty(0,int)
                    sse,l1,fixed,broken = sse0,l10,0,0
                    if idx.size:
                        gt = ref.reshape(-1,4)[idx]
                        a = cv.absdiff(orig.reshape(-1,4)[idx],gt)
                        b = cv.absdiff(pic.reshape(-1,4)[idx],gt)
                        sse += round(cv.norm(b,cv.NORM_L2SQR)-cv.norm(a,cv.NORM_L2SQR))
                        l1 += int(b.sum())-int(a.sum())
                        fixed = ((a.max(1)>=32)&(b.max(1)<=8)).sum()
                        broken = ((a.max(1)<=8)&(b.max(1)>=32)).sum()
                        if card==1:
                            for kind,val in [('loss',sse-sse0),('gain',sse0-sse),('rate',(sse-sse0)/max(1,sse0))]:
                                name = scope+'-'+m+'-'+kind
                                if val>0 and val>worst.get(name,(0,))[0]:
                                    d = np.zeros((h,w),np.float32)
                                    sign = -1 if kind=='gain' else 1
                                    d.flat[idx] = sign*(np.square(b.astype('f'))-np.square(a.astype('f'))).sum(1)
                                    heat = cv.boxFilter(d,-1,(88,46),normalize=False,borderType=0)
                                    y,x = np.unravel_index(heat.argmax(),heat.shape)
                                    x,y = np.clip(x,44,w-44)-44,np.clip(y,23,h-23)-23
                                    worst[name]=(val,tag,s,n,j,x,y)
                                    detail(folder,name,images,x,y,88,46,3)
                    area = {}
                    for k,(x,y,bw,bh) in boxes.items():
                        err = cv.absdiff(pic[y:y+bh,x:x+bw],ref[y:y+bh,x:x+bw])
                        area[k]=err.sum()
                        if k=='bar' and scope=='match':
                            for z in ('rim','glass'):
                                area[z]=err[masks[z]].sum()
                    log.writerow([tag,s,n,j,m,w*h,sse,l1,idx.size,fixed,broken,*[area.get(z,'') for z in zones]])
            if scope=='index' and batch!=archive[tag,s,n,card]:
                raise ValueError(('historical baseline mismatch',tag,s,n,batch,archive[tag,s,n,card]))
            f.flush()
    if card==1:
        with (folder/(scope+'-shots.csv')).open('w',newline='') as f:
            log=csv.writer(f,lineterminator='\n')
            log.writerow('file score tag start n slot x y'.split())
            for name,entry in worst.items():
                log.writerow([name,*entry])


if __name__=='__main__':
    cv.setNumThreads(2)
    out,work = map(Path,sys.argv[1:3])
    card = int(sys.argv[3])
    folder = out/str(card)
    folder.mkdir(exist_ok=True)
    release = Official(out,card)
    try:
        runner = Runner(work,card,['base','lite','trim'])
        try:
            for scope in sys.argv[4:]:
                compare(release,runner,folder,work.parent,scope,card)
        finally:
            runner.close()
    finally:
        release.close()
