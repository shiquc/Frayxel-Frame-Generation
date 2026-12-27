"""Trace one search level at a time. Uses only the two endpoint images to label game tracks."""
import ctypes as ct
import hashlib, sys
from pathlib import Path
import cv2 as cv
import numpy as np
from experiments.grid_shift.run import clips, devices, flow_grid, pair, gray, peak, table, SOURCE, CLIPS, read
from experiments.coverage.diagnose import scene

LEVELS=range(5,-1,-1)
def bind(g,work):
    trace=g.lib.fxTrace
    trace.argtypes=[ct.c_void_p,ct.c_wchar_p,ct.c_int,ct.c_int,ct.c_float,ct.c_uint,ct.c_uint,ct.c_void_p]
    def set_level(level=-1,mode=0,labels=None,file=None):
        h,w,data=0,0,None
        if labels is not None:
            assert labels.dtype==np.float32 and labels.flags.c_contiguous
            h,w=labels.shape[:2]
            data=labels.ctypes.data
        if trace(g.handle,file,level,mode,max(2/(1<<max(level,0)),0.8)**2,w,h,data):
            raise RuntimeError(g.lib.fxLastError())
    set_level(file=str(work/'probe.hlsl'))
    return set_level

def length(d):
    return np.sqrt((d*d).sum(axis=-1))

def track(a,b):
    a,b=gray(a),gray(b)
    pts=cv.goodFeaturesToTrack(a,16000,0.002,6,blockSize=5)
    if pts is None:return np.empty((0,2,2),np.float32)
    x=pts.reshape(-1,2)
    def lk(u,v,z,w):
        r,s,e=cv.calcOpticalFlowPyrLK(u,v,z,None,winSize=(w,w),maxLevel=5)
        return r.reshape(-1,2),(s[:,0]!=0)&(e[:,0]<12)
    y,m=lk(a,b,x,21)
    back,n=lk(b,a,y,21)
    other,k=lk(a,b,x,13)
    ok=m&n&k&(length(back-x)<0.7)&(length(other-y)<1)&(length(y-x)>3)
    for pt in (x,y):
        ok&=((pt>=12)&(pt<np.array(a.shape[::-1])-12)).all(1)
    return np.stack([x[ok],y[ok]],axis=1)

def synthetic():
    for seed in (12,23,34):
        for speed in (8,20):
            rgb,ids=scene(seed,-3,speed)
            s=[cv.cvtColor(cv.resize(u,(1280,720),interpolation=cv.INTER_NEAREST),cv.COLOR_RGB2RGBA) for u in rgb]
            for i,c in enumerate(['wide','thin'],1):
                y,x=np.nonzero(cv.resize(ids[0],(1280,720),interpolation=cv.INTER_NEAREST)==i)
                mask=(y%4==1)&(x%4==1)
                pts=np.stack([x[mask],y[mask]],axis=1).astype(np.float32)+0.5
                yield c,seed,'known',speed,4,s[0],s[2],s[4],np.stack([pts,pts+[8*speed,0]],axis=1).astype(np.float32)

def games():
    for row in read(SOURCE/'inputs.csv'):
        assert hashlib.sha256(CLIPS[row['clip']].read_bytes()).hexdigest()==row['sha256']
    for c,i,group,k,s in clips():
        for n in ([2,4] if k in (0,6,16) else [2]):
            a,b=s[2-n//2],s[2+n//2]
            yield c,i,group,k,n,a,s[2],b,None

def coords(pts,l):
    cells=((pts+0.5)//(4<<l)).astype(np.int32)
    return cells[:,:,1],cells[:,:,0],np.broadcast_to(np.arange(2),cells.shape[:2])

def labels_for(pts,l,shape):
    # One observed displacement per cell and direction. Prefer the most central track.
    step=4<<l
    y,x,d=coords(pts,l)
    key=(y*shape[1]+x)*2+d
    dist=((pts[:,:,0]+0.5-(x+0.5)*step)**2+(pts[:,:,1]+0.5-(y+0.5)*step)**2)
    order=np.argsort(dist.ravel())
    _,idx=np.unique(key.ravel()[order],return_index=True)
    sel=order[idx]
    ids=key.ravel()[sel]
    delta=pts[:,::-1]-pts
    goal=np.full(shape,30000,np.float32)
    goal.reshape(-1,2)[ids]=delta.reshape(-1,2)[sel]/(1<<l)
    return goal,ids,sel

def measure(z,r,bad):
    err=peak(z,r)
    return [round(cv.norm(z,r,cv.NORM_L2SQR)),round(cv.norm(z,r,cv.NORM_L1)),int((err>32).sum()),
            int(((bad>32)&(err<=16)).sum()),int(((bad<=16)&(err>32)).sum())]

def test(g,config,logs,out,row):
    c,i,group,k,n,a,r,b,pts=row
    key=[c,i,group,k,n]
    config()
    u=pair(g,a,b,2)[0]
    grid=[flow_grid(g,a.shape,l) for l in range(6)]
    cut=grid[5][0,0,0]>=16384
    if not cut and pts is None:pts=track(a,b)
    print(*key,'cut' if cut else len(pts),flush=True)
    logs[0].writerow(key+[int(cut),0 if cut else len(pts)])
    if cut or not len(pts):return
    data={'pts':pts}
    delta=pts[:,::-1]-pts
    def errors(grid,l):
        return length(grid.reshape(*grid.shape[:2],2,2)[coords(pts,l)]-delta)
    baseerr=np.array([errors(grid[l],l) for l in range(6)])
    data['baseerr']=baseerr
    bad=peak(u,r)
    baseline=measure(u,r,bad)
    name=f'{c}_{i}_{k}_{n}'
    for l in LEVELS:
        goal,ids,sel=labels_for(pts,l,grid[l].shape)
        tol=max(2,0.8*(1<<l))
        hit=baseerr[l].ravel()[sel]<=tol
        # Screen on the actual stored FP16 winner before applying a float32 replay.
        goal.reshape(-1,2)[ids[hit]]=30000
        final=baseerr[0]<=2
        config(l,0,goal)
        ctrl=pair(g,a,b,2)[0]
        assert np.array_equal(ctrl,u) and np.array_equal(flow_grid(g,a.shape,l),grid[l]),(key,l,'control')
        states=np.zeros(len(ids),np.uint8)
        for mode in [1,2]:
            config(l,mode)
            v=pair(g,a,b,2)[0]
            post=flow_grid(g,a.shape,l)
            if l<5:assert np.array_equal(flow_grid(g,a.shape,l+1),grid[l+1])
            changed=(post!=grid[l]).reshape(-1,2).any(1)
            assert changed.sum()==changed[ids].sum() and not changed[ids][hit].any()
            repaired=changed[ids]
            assert not states[repaired].any()
            states[repaired]=mode
            err=errors(post,l).ravel()[sel]
            assert (err[repaired]<=tol+0.5).all()
            last=errors(flow_grid(g,a.shape,0),0)
            data[f'err{l}_{mode}']=last
            good=last<=2
            logs[1].writerow(key+[l,mode,len(ids),hit.sum(),repaired.sum(),final.size,(~final).sum(),
                   (~final&good).sum(),(final&~good).sum(),*baseline[:3],*measure(v,r,bad),int((peak(u,v)>8).sum())])
        # A float winner can lie inside the tolerance while its FP16 store falls just outside.
        border=(states==0)&(~hit)
        assert (baseerr[l].ravel()[sel][border] <= tol+0.5).all()
        states[border]=3
        data[f'sel{l}']=sel
        data[f'state{l}']=states
    np.savez_compressed(out/(name+'.npz'),**data)

def main(work,tag,card):
    out=work/tag
    out.mkdir()
    with devices(work,card,['base']) as d,(out/'cases.csv').open('x',newline='',buffering=1) as f,(out/'scores.csv').open('x',newline='',buffering=1) as h:
        logs=[table(f,'clip center group rank gap cut tracks'),table(h,'clip center group rank gap level mode labels hit repaired endpoints lost regain harm sse0 l10 bad0 sse l1 bad fix break diff8')]
        g=d['base']
        config=bind(g,work)
        for row in (synthetic() if tag.startswith('synth') else games()):
            if tag.startswith('quick') and row[3]!=0:continue
            test(g,config,logs,out,row)

if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(),sys.argv[2],int(sys.argv[3]))
