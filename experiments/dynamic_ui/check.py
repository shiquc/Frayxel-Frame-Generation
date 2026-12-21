"""D3D11 SDR HUD transitions. The nearest control gets a known ROI offline."""
import csv
from pathlib import Path
from itertools import islice
import hashlib
import sys
import cv2
import numpy as np
from experiments.bursts.scan import endpoints, rgba, variants, frames

BAR = np.s_[44:60,44:444]
TEXT = np.s_[32:72,460:538]


def synthetic(n, speed, color, old, new):
    rng = np.random.default_rng(881)
    tex = rng.integers(20,185,(64,132,3),dtype=np.uint8)
    bg = cv2.resize(tex,(1056,540),interpolation=cv2.INTER_LINEAR)
    seq = []
    for i in range(n+1):
        x = round(48+speed*(i/n-0.5))
        im = bg[:,x:x+960].copy()
        im[28:76,36:544] = (22,26,32)
        hp = round(old+(new-old)*i/n)
        im[44:60,44:44+4*hp] = color
        cv2.putText(im,str(hp),(466,64),cv2.FONT_HERSHEY_SIMPLEX,1.05,(255,255,255),2,cv2.LINE_AA)
        seq.append(im)
    return seq


def hp_read(bar, channel):
    # Mean occupied width, independent of whether the fill is contiguous.
    on = bar[:,:,channel] >= 136
    width = on.sum(1)
    return on.mean()*100, np.ptp(width)/4, int(np.count_nonzero(on[:,1:] & ~on[:,:-1]))


def compare(w, key, target, pred, a, b, channel=None):
    delta = np.abs(target.astype(np.int16)-pred)
    mask = np.any(a!=b,axis=2) | np.any(target!=a,axis=2)
    bad = delta.max(axis=2)>32
    stats = ['']*5
    if channel is not None:
        hp = hp_read(target,channel)[0]
        value,spread,holes = hp_read(pred,channel)
        stats = [hp,value,abs(hp-value),spread,holes]
    w.writerow([*key,*stats,round(delta.mean(),5),mask.sum(),(bad & mask).sum(),
                int(np.array_equal(pred,a)),int(np.array_equal(pred,b))])


def check(gpu, card, w, real, folder):
    gallery = []
    for n in [4,6]:
        for speed in [0,96,-96]:
            for channel, color in enumerate([(250,36,36),(36,250,36)]):
                for old,new in [(80,80),(80,72),(80,40),(40,80)]:
                    seq = synthetic(n,speed,color,old,new)
                    a,b,out = endpoints(seq)
                    rgba(gpu,a,b,n,out)
                    for i,p in enumerate(out,1):
                        near = seq[0 if 2*i<n else -1]
                        for method,im in [('base',p[:,:,:3]),('near',near)]:
                            for mode,truth in [('smooth',seq[i]),('early',seq[-1]),('late',seq[0])]:
                                for label,r in [('bar',BAR),('digits',TEXT)]:
                                    key=[card,n,speed,channel,old,new,i,mode,label,method]
                                    compare(w,key,truth[r],im[r],seq[0][r],seq[-1][r],
                                            channel if label=='bar' else None)
                        if card==1 and speed==96 and channel==1 and n==4 and (old,new)==(80,40):
                            gallery.append(np.hstack([im[28:76,36:544,:3] for im in (seq[i],p)]))
    if gallery:
        cv2.imwrite(str(folder/'hp.png'),np.vstack(gallery)[:,:,::-1])
    for name,seq,r in real:
        a,b,out = endpoints(seq)
        rgba(gpu,a,b,4,out)
        rows=[]
        for i,p in enumerate(out,1):
            near = seq[0 if i<2 else -1]
            for method,im in [('base',p[:,:,:3]),('near',near)]:
                compare(w,[card,4,'','','','',i,'recorded',name,method],
                        seq[i][r],im[r],seq[0][r],seq[-1][r])
            rows.append(np.hstack([im[r][:,:,:3] for im in (seq[i],p,near)]))
        if card==1:
            cv2.imwrite(str(folder/(name+'.png')),np.vstack(rows)[:,:,::-1])


def run(clips, folder, dest):
    real=[]
    with (Path(__file__).parents[1]/'bursts/results/clips.csv').open() as f:
        hashes={r['clip']:r['sha256'] for r in csv.DictReader(f)}
    for name,path,start,r in [('panel',clips/'extra/network-selection.mp4',316,np.s_[300:480,1068:1252]),
                              ('portrait',clips/'12.mp4',560,np.s_[156:300,:128])]:
        assert hashlib.sha256(path.read_bytes()).hexdigest()==hashes[path.stem]
        stream=frames(path)
        seq=list(islice(stream,start,start+5))
        stream.close()
        real.append((name,seq,r))
    with dest.open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow('card n speed channel old new slot mode area method hp read abs_error spread holes mae mask bad equals_a equals_b'.split())
        for card in [1,0]:
            with variants(folder,card,['base'],False) as gpus:
                check(gpus['base'],card,w,real,folder)


if __name__=='__main__':
    cv2.setNumThreads(2)
    run(*map(Path,sys.argv[1:]))
