"""One pass. Only P, A, B, original SDK interpolation, motion and diagnostics enter inputs()."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent
T=ROOT.parent
RECON=T/'frayxel-reconstruct084'
sys.path[:0]=[str(ROOT),str(RECON)]
from signals import *
from inventory import records
from collections import defaultdict
from experiments.history.evaluate import SOURCES
cv.setNumThreads(1)

def grab(p,need,hd):
    cap=cv.VideoCapture(str(p),cv.CAP_FFMPEG,[cv.CAP_PROP_N_THREADS,1])
    if not cap.isOpened():raise FileNotFoundError(p)
    try:
        for pos in range(max(need)+1):
            if not cap.grab():raise EOFError((p,pos))
            if pos not in need:continue
            ok,im=cap.retrieve()
            assert ok
            h,w=im.shape[:2]
            if hd:
                im=cv.resize(im[:w*9//16],(1920,1080),interpolation=cv.INTER_AREA)
            elif max(h,w)>1280:
                scale=1280/max(h,w)
                im=cv.resize(im,(round(w*scale),round(h*scale)),interpolation=cv.INTER_AREA)
            yield pos,cv.cvtColor(im,cv.COLOR_BGR2RGB)
    finally:cap.release()

def footage(rs):
    # Decode in sequence, retaining a bounded window of needed frames.
    paths=defaultdict(list)
    for r in rs:paths[r['path']].append(r)
    for path,rr in paths.items():
        rr=sorted(rr,key=lambda r:r['start']+r['n'])
        need=set()
        for r in rr:
            k,n=r['start'],r['n']
            need.update([k-n,*range(k,k+n+1)])
        cache={}
        stream=grab(path,need,rr[0]['group']!='test')
        for r in rr:
            k,n,c=r['start'],r['n'],r['clip']
            if k+n not in cache:
                for j,img in stream:
                    cache[j]=img
                    if j==k+n:break
            seq=[cache[k+l] for l in range(n+1)]
            if r['group']!='six':
                with np.load(T/'frayxel-tiny-choice-075'/'1'/f'{c}_{k}_{n}.npz') as z:
                    saved=z['frames']
                    assert all(np.array_equal(a,b) for a,b in zip(seq,saved)),(c,k,n)
            yield r,cache[k-n],seq
            cache={pos:im for pos,im in cache.items() if pos>=k+n-12}
        stream.close()

def add(tile):
    h,w=tile.shape[:2]
    z=cv.copyMakeBorder(tile.astype('f',copy=False),0,(-h)%8,0,(-w)%8,cv.BORDER_CONSTANT,value=0)
    return cv.resize(z,(z.shape[1]//8,z.shape[0]//8),interpolation=cv.INTER_AREA)*64
def mag(z):
    return cv.magnitude(z[:,:,0],z[:,:,1])
def sample(a,xy):
    return cv.remap(a,xy,None,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
def diff(a,b):return np.max(np.abs(a-b),axis=2)
def blur(x):return cv.blur(x,(3,3),borderType=cv.BORDER_REPLICATE)
def input_static(p,a,b,prev,cur):
    # Four RGB samples per 8x8 block. Work on grid centers (4x+1.5,4y+1.5).
    h,w=a.shape[:2]
    gh,gw=cur.shape[:2]
    iy,ix=np.indices((gh,gw),dtype='f')
    xy=np.stack((ix,iy),axis=2)
    point=xy*4+1.5
    small=[sample(im,point).astype('f') for im in (p,a,b)]
    past=None if prev.max()>=16000 else -np.ascontiguousarray(prev[:,:,2:4])
    fg=np.ascontiguousarray(cur[:,:,:2])
    bg=np.ascontiguousarray(cur[:,:,2:])
    return xy,point,small,fg,bg,past,prev
def inputs(context,data,mid,t,n,area):
    xy,point,(P,A,B),fg,bg,past,prev=context
    mean=lambda x:cv.resize(x,None,fx=.5,fy=.5,interpolation=cv.INTER_AREA) if x.shape[0]%2==x.shape[1]%2==0 else cv.resize(cv.copyMakeBorder(x,0,x.shape[0]%2,0,x.shape[1]%2,cv.BORDER_REPLICATE), (area.shape[1],area.shape[0]),interpolation=cv.INTER_AREA)
    geo,photo,change=cv.split(add(data)/area[...,None])
    aa=xy+t*.25*bg
    aa=xy-t*.25*sample(fg,aa)
    v=sample(fg,aa);bb=aa+.25*v
    first=sample(A,aa)
    last=sample(B,bb)
    M=sample(mid,point).astype('f')
    near=lambda x:mag(x-blur(x))
    # Common two-frame features are available to both groups.
    now=[photo,geo,change,blur(photo),blur(change),
         mean(mag(v)),mean(near(v)),mean(mag(v+sample(bg,bb))),
         mean(diff(first,last)),mean(diff(M,first)),mean(diff(M,last)),
         mean(diff(M,blur(M))),mean(diff(A,blur(A))),mean(diff(B,blur(B))),
         np.full_like(photo,4*t*(1-t)),np.full_like(photo,n)]
    # Sign of A->P is reversed. All motions expressed in full size pixels per source gap.
    if past is not None:
        u=sample(past,aa)
        pp=aa-.25*u
        pred=aa+.25*u
        ah=xy-t*.25*sample(past,xy)
        ah=xy-t*.25*sample(past,ah)
        old=sample(P,pp)
        future=sample(B,pred)
        check=sample(prev[:,:,:2],pp)
        mismatch=mag(u-v)
        rel=mismatch/(1+mag(u)+mag(v))
        h=[mismatch,rel,mag(u),near(u),mag(check-u),diff(first,old),
           diff(first,future),diff(M,sample(A,ah)),diff(first,future)-diff(first,last)]
        h[-1]=np.maximum(h[-1],0)
        history=list(map(mean,h))
    else:history=[np.zeros_like(photo)]*9
    # All maps are computed before truth is accessed.
    x=np.stack(now+history,axis=-1)
    assert np.isfinite(x).all()
    return x

def grade(mid,truth,prev,area):
    err=cv.subtract(mid,truth,dtype=cv.CV_16S)
    bad=maximum(mid,truth)>32
    edges,band=contours(truth);pred,cover=contours(mid)
    square=cv.subtract(mid,truth,dtype=cv.CV_32F)
    sse=sum(cv.multiply(z,z) for z in cv.split(square))
    jumps=np.zeros_like(area) if prev is None else add(sum(cv.split(cv.absdiff(prev,err))))
    return np.stack([area,add(bad),add(pred>band),add(edges>cover),add(sse),jumps],axis=2).astype('i'),err
def run():
    rr=records()
    assert len(rr)==111
    assert all(r['ab']==r['pa']=='EXACT' for r in rr if r['group']!='six')
    ref={}
    for f in (RECON/'full').glob('1-*/rank.csv'):
        for r in read(f):
            if r['zone']=='all' and r['method']=='photo' and r['group'] in ('hd','test'):
                ref[r['clip'],int(r['start']),int(r['n']),int(r['slot'])]=[int(r[v]) for v in ('pixels','bad','extra','missing','sse')]
    assert len(ref)==200
    folder=ROOT/'cache';folder.mkdir(exist_ok=True)
    path=ROOT/'batches.csv'
    done={(r['clip'],int(r['start']),int(r['n'])) for r in read(path)} if path.exists() and any(folder.glob('*.npz')) else set()
    for c,k,n in done:
        assert all((folder/f'{c}_{k}_{n}_{j}.npz').exists() for j in range(1,n))
    rr=[r for r in rr if (r['clip'],r['start'],r['n']) not in done]
    if not rr:return
    with device(1) as g,probe(1) as q,path.open('a' if done else 'w',newline='',buffering=1) as out:
        print(g.adapter,q.adapter,flush=True)
        sanity({'base':g,'confidence':q})
        log=csv.writer(out)
        if not done:log.writerow('group clip start n current_cut past_cut frames prior_gpu_ms history_cpu_ms'.split())
        for it,(r,p,seq) in enumerate(footage(rr)):
            c,k,n=r['clip'],r['start'],r['n']
            a,b=seq[0],seq[-1]
            output,prev=gpu(p,a,2,g)
            past_ms=g.timing.flow_ms+g.timing.fusion_ms
            del output
            base,cur,diag=renders(g,q,a,b,n)
            cut=cur.max()>=16000
            ts=time.perf_counter()
            data=None if cut else input_static(p,a,b,prev,cur)
            area=add(np.ones(a.shape[:2],'f'))
            spent=time.perf_counter()-ts
            earlier=None
            for j,(mid,signal) in enumerate(zip(base,diag),1):
                tic=time.perf_counter()
                features=np.zeros((*area.shape,25),'f') if cut else inputs(data,signal,mid,j/n,n,area)
                spent+=time.perf_counter()-tic
                counts,earlier=grade(mid,seq[j],earlier,area)
                if r['group']!='six':
                    assert counts.sum((0,1))[:5].tolist()==ref[c,k,n,j],(c,k,n,j)
                np.savez(folder/f'{c}_{k}_{n}_{j}.npz',x=features,y=counts)
            log.writerow([r['group'],c,k,n,int(cur.max()>=16000),int(prev.max()>=16000),n-1,past_ms,round(1000*spent,2)])
            if it%8==0:print(it,c,k,n,flush=True)
        print('done',len(done)+it+1,flush=True)
if __name__=='__main__':run()
