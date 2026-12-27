import os,sys,time,csv,ctypes as ct
from pathlib import Path
HERE=Path(__file__).resolve().parent
BANK=HERE.parent/'frayxel-edge-bank084'
sys.path[:0]=[str(HERE),str(BANK)]
from probe import *
from run import synthetic,maximum,contours,contour_counts
from experiments.confidence.evaluate import sanity
diagnostic=HERE/'build/Release/frayxel_flow_probe.dll'
def probe(card):
    os.environ['FRAYXEL_DLL']=str(diagnostic)
    return D3D11(adapter=card,shader=HERE/'diagnostic/frayxel/midpoint.hlsl')
lib=ct.CDLL(str(HERE/'back.dll'))
lib.back.argtypes=[pp,pp,pp,ip,ip,ip,ip,ct.c_float,pp];lib.back.restype=None
lib.choose.argtypes=[pp,pp,pp,ip,pp,pp];lib.choose.restype=None
def ptr(a):
    assert a.flags.c_contiguous
    return a.ctypes.data
def reconstruction(a,b,mid,flow,t):
    h,w=a.shape[:2]
    assert flow.shape[0]>=h and flow.shape[1]>=w and flow.dtype==np.float32
    assert mid.shape==a.shape==b.shape and mid.dtype==a.dtype==b.dtype==np.uint8
    buf=np.zeros((2,h,w,6),'f')
    for j,(s,beta) in enumerate([(a,t),(b,1-t)]):
        lib.back(ptr(s),ptr(mid),ptr(flow),w,h,flow.shape[1],2*j,beta,ptr(buf[j]))
    ca,cb=buf[0,...,0],buf[1,...,0]
    risk=(buf[0,...,1]+buf[1,...,1])/np.maximum(ca+cb,1e-5)
    return buf.reshape(2,-1,6),risk
def exact(buf,idx,delta):
    # Exact change in squared reconstruction residual if one middle pixel is changed.
    e=buf[:,idx,:]
    g=-2*(e[:,:,3:]*delta).sum(2)-e[:,:,2]*(delta*delta).sum(1)[None,:]
    return g,e[:,:,0]
def transport_bank(a,b,grid):
    p=paths_for(a,b) if grid.max()<16000 else None
    if p is None:return []
    x,y=p[:2];d=proposals(p,grid)
    return [transport(a,b,x,y,d[m]) for m in 'GLRCP']
def options(base,tr,t):
    h,w=base.shape[:2]
    result=base.copy();best=np.full((h,w),161,'i')
    if not tr:
        yield 'chain',result,best
        yield 'square',result,best
        return
    for i,r in enumerate(tr):
        if i==3:common=result.copy();shared=best.copy()
        if i==4:result=common;best=shared
        pos,val,cost=project(r,t,w)
        assert pos.dtype==val.dtype==cost.dtype==np.int32 and len(pos)==len(cost)==len(val)
        lib.choose(ptr(pos),ptr(val),ptr(cost),len(pos),ptr(best),ptr(result))
        if i>=3:yield ('chain' if i==3 else 'square'),result,best
def renders(g,q,a,b,n):
    base,grid=gpu(a,b,n,g)
    data=q.interpolate_batch(a,b,n)
    assert np.array_equal(grid,flow_grid(q,a.shape,0))
    return base,grid,data
if __name__=='__main__':
    with device(1) as g,probe(1) as q:
        print(g.adapter,q.adapter)
        sanity({'base':g,'confidence':q})
        for c,k,n in FOCUS:
            seq=load_seq(c,k,n)
            a,b=seq[0],seq[-1]
            m,grid,data=renders(g,q,a,b,n)
            print(c,k,n,np.max(abs(data[0,:,:,2].astype('i')-maximum(a,b))),data[0].mean((0,1)))
            field=cv.resize(grid,None,fx=4,fy=4)
            acc,risk=reconstruction(a,b,m[0],field,1/n)
            print(risk.mean(),risk.max(),acc[:,:,0].mean())
