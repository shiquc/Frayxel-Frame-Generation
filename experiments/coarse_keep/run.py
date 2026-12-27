from contextlib import ExitStack,contextmanager
from pathlib import Path
import csv,sys,os,ctypes as ct
from unittest.mock import patch
import cv2 as cv
import numpy as np
from frayxel.gpu import D3D11
from experiments.flow12.build import edit
from experiments.side11.bench import rgba
from experiments.coverage.diagnose import flow_grid
from experiments.pan_luma.build import ROOT
HERE=Path(__file__).resolve().parent
cv.setNumThreads(2)

def shader(m):
    s=(ROOT/'frayxel/midpoint.hlsl').read_text(encoding='utf8')
    code=(HERE/'keep.hlsl').read_text(encoding='utf8')
    s=edit(s,'#ifdef FX_PROBE_REUSE\n// Keep',code+'\n#ifdef FX_PROBE_REUSE\n// Keep')
    s=edit(s,'    return best;\n}\n#undef TRACK_RUNNER','''    if (!coarsest) best = protect(p,reverse,best,cost,spacing);
    return best;
}
#undef TRACK_RUNNER''')
    return '#define '+m.upper()+' 1\n'+s

@contextmanager
def devices(work,card,names):
    unknown=set(names)-{'base','lock','check','strict','rematch','fast','safe','margin'}
    if unknown or len(names)!=len(set(names)):
        raise ValueError(f'Unknown or duplicate variant in {names}')
    with ExitStack() as stack:
        dev={}
        for m in names:
            with patch.dict(os.environ,FRAYXEL_DLL=str(work/'build/Release/probe.dll')):
                g=stack.enter_context(D3D11(card,shader=ROOT/'frayxel/midpoint.hlsl'))
            assert g.embedded_shaders
            if m!='base':
                f=work/(m+'.hlsl')
                f.write_text(shader(m),encoding='utf8')
                swap=g.lib.fxSwapSearch
                swap.argtypes=[ct.c_void_p,ct.c_wchar_p,ct.c_bool]
                if swap(g.handle,str(f),False):raise RuntimeError(g.lib.fxLastError())
            dev[m]=g
        yield dev

def wall(picks):
    v=cv.VideoCapture(str(ROOT/'runs/showcase_dev5/top10e/v42228.h264'))
    buf=[]
    for i in range(max(picks)+3):
        ok,pic=v.read()
        assert ok
        buf=(buf+[pic])[-5:]
        if i-2 in picks:
            yield i-2,[cv.cvtColor(im,cv.COLOR_BGR2RGBA) for im in buf]
    v.release()

def compare(out,name,imgs,box):
    x,y,w,h=box
    a=np.hstack([cv.cvtColor(im[y:y+h,x:x+w],cv.COLOR_RGBA2BGR) for im in imgs])
    cv.imwrite(str(out/(name+'.png')),a)

def table(file,cols):
    log=csv.writer(file,lineterminator='\n')
    log.writerow(cols.split())
    return log

def pair(g,a,b,n):
    out=np.empty((n-1,*a.shape),np.uint8)
    rgba(g,a,b,n,out)
    return out

def trace(dev,out):
    centers={356:1620,357:1403,358:1157,359:988,360:933}
    with (out/'trace.csv').open('x',newline='') as f:
        log=table(f,'i gap method expected forward5 forward4 forward3 forward2 forward1 forward0 backward0 left right contrast')
        for i,seq in wall([356,357,358,359]):
            for n in [1,2]:
                if i+n not in centers:continue
                x,y=centers[i],centers[i+n]
                panels=[seq[2]]
                if n==2:panels.append(seq[3])
                for m,g in dev.items():
                    im=pair(g,seq[2],seq[2+n],2)[0]
                    panels.append(im)
                    values=[]
                    for l in reversed(range(6)):
                        flow=flow_grid(g,im.shape,l)
                        step=4<<l
                        ys=np.arange(270,460)//step
                        values.append(float(np.median(flow[ys,x//step,0])))
                    back=float(np.median(flow[ys,y//4,2]))
                    gray=cv.cvtColor(im[270:460,y-64:x+64],cv.COLOR_RGBA2GRAY).mean(0)
                    log.writerow([i,n,m,y-x,*values,back,y-64+gray.argmin(),x,round(np.median(gray)-gray.min(),2)])
                    if n==1:print(i,m,*values,back,round(np.median(gray)-gray.min(),2),flush=True)
                panels.append(seq[2+n])
                compare(out,f'seam-{i}-{n}',panels,(y-52,250,x-y+104,210))

def gray(im):
    return cv.cvtColor(im,cv.COLOR_RGBA2GRAY)

def grad(im):
    a=gray(im)
    return cv.magnitude(cv.Sobel(a,cv.CV_32F,1,0),cv.Sobel(a,cv.CV_32F,0,1))*.25

def samples(job):
    if job=='game':
        from experiments.pan_luma.real import load,clips
        rows=load(ROOT/'docs/benchmarks/balanced/results/quality.csv')
        sel={(r['clip'],int(r['start'])) for r in rows if r['clip'] not in ('size','hdr')}
        assert len(sel)==26
        for c,s,seq in clips(ROOT.parent/'.test-tmp',ROOT/'experiments/pan_luma/results',sel):
            for n in (2,4):
                yield 'game',c,s,n,seq[:n+1]
    elif job=='pan':
        from experiments.pan_luma.probe import pan
        for x in (8,15,19,23,32,48,64):
            for sign in (-1,1):
                yield 'pan',str(sign*x),0,4,pan(sign*x)
    else:
        with (ROOT/'experiments/wall_turn/results/windows.csv').open() as f:
            picks={i:r['group'] for r in csv.DictReader(f) for i in range(int(r['first_center']),int(r['last_center'])+1)}
        for i,seq in wall(picks):
            for n in (2,4):
                yield picks[i],'wall',i-n//2,n,seq[2-n//2:3+n//2]

def evaluate(dev,out,job):
    with (out/(job+'.csv')).open('x',newline='',buffering=1) as f:
        log=table(f,'group clip start n slot method sse l1 area bad strong weak changed')
        for k,(group,c,s,n,seq) in enumerate(samples(job)):
            if k%30==0:print(job,k,flush=True)
            gen={m:pair(g,seq[0],seq[n],n) for m,g in dev.items()}
            for j in ([n//2] if job=='wall' else range(1,n)):
                gt=seq[j]
                box=np.s_[200:485,425:1625] if job=='wall' else np.s_[:,:]
                target=gray(gt[box])
                a=grad(gt[box])
                strong=a>=35
                orig=gen['base'][j-1]
                for m,pics in gen.items():
                    im=pics[j-1]
                    sse=round(cv.norm(gt,im,cv.NORM_L2SQR))
                    l1=int(cv.norm(gt,im,cv.NORM_L1))
                    if m=='base' or not np.array_equal(im,orig):
                        d=cv.absdiff(gray(im[box]),target)
                        weak=cv.dilate(grad(im[box]),np.ones((5,5),np.uint8))<a*0.5
                        values=[int(d.sum()),int((d>=24).sum()),int(strong.sum()),int((strong&weak).sum())]
                        if m=='base':baseline=values
                    else:values=baseline
                    log.writerow([group,c,s,n,j,m,sse,l1,*values,np.count_nonzero(im.view('u4')!=orig.view('u4'))])
                crops={355:(430,206,330,342),444:(1170,170,417,336),812:(845,210,320,360),658:(1350,162,420,378),357:(1040,180,500,405)}
                if job=='wall' and s+j in crops:
                    compare(out,f'case-{s+j}-{n}',[gt,*[v[j-1] for v in gen.values()]],crops[s+j])

def timed_inputs(job):
    if job=='bench':
        from experiments.stroke.timing import pairs
        for tag,(a,b) in pairs(ROOT.parent/'.test-tmp'):
            for n in (2,4):
                yield tag,n,a,b
    else:
        for i,seq in wall([355,441,444,658,796,812]):
            for n in (2,4):
                yield i,n,seq[2-n//2],seq[2+n//2]

def bench(dev,out,job):
    with (out/(job+'.csv')).open('x',newline='') as f:
        log=table(f,'case n round method flow fusion')
        for tag,n,a,b in timed_inputs(job):
            buf=np.empty((n-1,*a.shape),np.uint8)
            for i in range(-6,24):
                for k in range(len(dev)):
                    m=list(dev)[(k+i)%len(dev)]
                    ms=rgba(dev[m],a,b,n,buf)
                    if i>=0:
                        assert min(ms)>0
                        log.writerow([tag,n,i,m,*ms])
            f.flush()

def main():
    work=Path(sys.argv[1])
    card=int(sys.argv[2])
    dest=work/sys.argv[3]
    dest.mkdir(exist_ok=True)
    with devices(work,card,['base',*sys.argv[5:]]) as dev:
        for job in sys.argv[4].split(','):
            if job in ('wall','game','pan'):evaluate(dev,dest,job)
            elif job in ('bench','turns'):bench(dev,dest,job)
            elif job=='trace':trace(dev,dest)
            else:raise ValueError(job)

if __name__=='__main__':main()
