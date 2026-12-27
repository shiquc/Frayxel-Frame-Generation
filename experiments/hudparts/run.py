"""Same inputs, backend, native stream and output slots for every mode."""
import csv
import ctypes as ct
from pathlib import Path
import sys
import cv2 as cv
import numpy as np

from experiments.panel.cells import regions
from experiments.stroke.check import BOX, windows, save
from experiments.stroke.timing import pairs

MODES = 'base full nostate nocomp nosearch nodonor noedge direct track'.split()
VALID = set(MODES+['lite','icon','trim','badge'])


class Runner:
    valid = VALID

    def __init__(self, root, card, methods):
        if not set(methods)<=self.valid or len(set(methods))!=len(methods):
            raise ValueError(methods)
        self.dll = d = ct.CDLL(str(root/'build/Release/parts.dll'))
        p, u = ct.c_void_p, ct.c_uint
        d.createTrial.argtypes = [u,ct.c_char_p]
        d.createTrial.restype = p
        d.releaseTrial.argtypes = [p]
        d.releaseTrial.restype = None
        d.pairTrial.argtypes = [p,u,u,u,p,p,p,p]
        self.gpus = {m:d.createTrial(card,m.encode()) for m in methods}
        assert all(self.gpus.values())

    def close(self):
        for gpu in self.gpus.values():
            self.dll.releaseTrial(gpu)

    def render(self, m, a, b, n):
        h,w,c = a.shape
        assert a.shape==b.shape and c==4 and 2<=n<=6
        assert all(t.dtype==np.uint8 and t.flags.c_contiguous for t in (a,b))
        buf = np.empty((n-1,h,w,4),np.uint8)
        ms = np.zeros(2)
        code = self.dll.pairTrial(self.gpus[m],w,h,n,a.ctypes.data,b.ctypes.data,
                                  buf.ctypes.data,ms.ctypes.data)
        if code or ms.sum()<=0:
            raise RuntimeError((m,code,ms))
        return buf,ms


def icons(offsets=False):
    for seed in range(12 if offsets else 3):
        rnd = np.random.default_rng(seed)
        bg = cv.resize(rnd.integers(0,190,(120,208,3),dtype=np.uint8),(832,480))
        x0,y0 = (280+seed*7,185+(seed*23)%80) if offsets else (340,210)
        for dx in ([-21,7,15,24,None] if offsets else [0,6,12,24,None]):
            seq = []
            for j in range(4):
                x = 48+j*12
                im = bg[:,x:x+720].copy()
                if dx is not None:
                    p = (x0+round(j*dx/3),y0+(3*j if offsets else 0))
                    cv.circle(im,p,19,(250,)*3,3)
                    cv.putText(im,'E',(p[0]-8,p[1]+9),cv.FONT_HERSHEY_SIMPLEX,0.8,(255,)*3,2)
                seq.append(cv.cvtColor(im,cv.COLOR_RGB2RGBA))
            yield 'icon'+str(dx),seed,3,seq,{'mark':(x0-47 if offsets else 305,y0-34,100,70)}


def footage(root,scope):
    if scope=='cross':
        from experiments.contour.games import ROOT, sequences
        with (ROOT/'experiments/showcase080/results/sources.csv').open(encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                for start,seq in sequences(row):
                    for n in (2,4):
                        yield row['id'],start,n,seq[:n+1],{}
    elif scope in ('icons','offsets'):
        yield from icons(scope=='offsets')
    elif scope=='match':
        v = cv.VideoCapture(str(root/'frayxel-minecraft-081/lumberjack_starter.mp4'))
        assert v.set(1,290)
        data = [cv.cvtColor(v.read()[1],cv.COLOR_BGR2RGBA) for _ in range(76)]
        v.release()
        for j in range(0,75,3):
            yield 'match',290+j,3,data[j:j+4],{'strip':BOX['strip'],'bar':BOX['bar']}
    else:
        yield from windows(root,scope)


def compare(r,root,dest,scope,methods,path):
    masks = regions()
    with path.open('w', newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        log.writerow('case start n slot method rgb fixed broken diff flow fusion strip bar rim glass aim board chat quest title name hp skill jack lock buttons mark'.split())
        last = None
        for tag,start,n,seq,boxes in footage(root,scope):
            if last!=tag:
                print(tag, flush=True)
                last = tag
            shots = []
            for m in methods:
                buf,ms = r.render(m,seq[0],seq[-1],n)
                if m=='base':
                    base = buf
                for j,pred in enumerate(buf,1):
                    ref = seq[j]
                    idx = np.flatnonzero(pred.view('u4').ravel()!=base[j-1].view('u4').ravel())
                    fixed = broken = 0
                    if idx.size:
                        gt = ref.reshape(-1,4)[idx]
                        old = cv.absdiff(base[j-1].reshape(-1,4)[idx],gt).max(1)
                        new = cv.absdiff(pred.reshape(-1,4)[idx],gt).max(1)
                        fixed = ((old>=32)&(new<=8)).sum()
                        broken = ((new>=32)&(old<=8)).sum()
                    zones = {}
                    for key,(x,y,w,h) in boxes.items():
                        diff = cv.absdiff(ref[y:y+h,x:x+w],pred[y:y+h,x:x+w])
                        zones[key] = diff.sum()
                        if key=='bar' and tag=='match':
                            for k,mask in masks.items():
                                zones[k] = diff[mask].sum()
                    log.writerow([tag,start,n,j,m,int(cv.norm(ref,pred,cv.NORM_L1)),fixed,broken,
                                  idx.size,*ms,*[zones.get(k,'') for k in
                                  'strip bar rim glass aim board chat quest title name hp skill jack lock buttons mark'.split()]])
                    roi = {('match',308,3,1):(500,650,280,70),('wwe',252,4,2):(104,940,124,30),
                           ('pvp',4091,4,3):(1153,216,126,210),
                           ('hunter',180,4,2):(1556,149,240,26)}
                    key = (tag,start,n,j)
                    if key in roi or (scope=='icons' and start==0 and j==1):
                        x,y,w,h = roi.get(key,(305,176,100,70))
                        if w:
                            if not shots:
                                shots.append(ref[y:y+h,x:x+w].copy())
                            shots.append(pred[y:y+h,x:x+w].copy())
            if shots:
                save(dest,tag+'-'+str(start),shots,2)
            f.flush()


def timing(r,root,methods,path,rounds):
    with path.open('w',newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        log.writerow('case n round method flow fusion'.split())
        for tag,(a,b) in pairs(root):
            print(tag,flush=True)
            for n in (2,4):
                for i in range(-4,rounds):
                    for k in range(len(methods)):
                        m = methods[(i+k)%len(methods)]
                        _,ms = r.render(m,a,b,n)
                        if i>=0:
                            log.writerow([tag,n,i,m,*ms])
                f.flush()


if __name__=='__main__':
    cv.setNumThreads(2)
    work = Path(sys.argv[1])
    dest = work/sys.argv[2]
    dest.mkdir(exist_ok=True,parents=True)
    card = int(sys.argv[3])
    methods = sys.argv[5:] or MODES
    assert methods[0]=='base'
    r = Runner(work,card,methods)
    try:
        for scope in sys.argv[4].split(','):
            path = dest/(scope+'.csv')
            if scope.startswith('time'):
                timing(r,work.parent,methods,path,int(scope[4:]))
            else:
                compare(r,work.parent,dest,scope,methods,path)
    finally:
        r.close()
