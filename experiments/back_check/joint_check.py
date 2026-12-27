"""Recompute the endpoint objective AFTER writing ALL accepted changes, including bilinear interactions."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from grade import *
def endpoint(src,frames,flow,t):
    h,w=src.shape[:2]
    totals=np.zeros(len(frames),'d')
    for top in range(0,h,96):
        end=min(h,top+96)
        u=np.arange(w,dtype='f')[None,:]+t*flow[top:end,:w,0]
        v=np.arange(top,end,dtype='f')[:,None]+t*flow[top:end,:w,1]
        ok=(u>=0)&(v>=0)&(u<=w-1)&(v<=h-1)
        u=u[ok].astype('d');v=v[ok].astype('d')
        x=u.astype('i');y=v.astype('i')
        x1=np.minimum(w-1,x+1);y1=np.minimum(h-1,y+1)
        dx=(u-x)[:,None];dy=(v-y)[:,None]
        goal=src[top:end][ok]
        for i,f in enumerate(frames):
            val=(1-dy)*((1-dx)*f[y,x]+dx*f[y,x1])+dy*((1-dx)*f[y1,x]+dx*f[y1,x1])
            totals[i]+=((val-goal)**2).sum()
    return totals
def run():
    prev={}
    for p in (HERE/'full').glob('1-*/quality.csv'):
        for r in read(p):prev[r['clip'],int(r['start']),int(r['n']),int(r['slot']),r['method']]=int(r['sse'])
    with device(1) as g,probe(1) as q,(HERE/'joint_check.csv').open('x',newline='') as f:
        log=csv.writer(f)
        log.writerow('clip start n slot method error_A error_B error_mid'.split())
        for (c,k,n) in FOCUS:
            seq=load_seq(c,k,n);a,b=seq[0],seq[-1]
            base,grid,data=renders(g,q,a,b,n)
            flow=cv.resize(grid,None,fx=4,fy=4);tr=transport_bank(a,b,grid)
            for j,mid in enumerate(base,1):
                t=j/n;acc,risk=reconstruction(a,b,mid,flow,t)
                _,maps,_=ranking(data[j-1],risk)
                _,cand,_=next(options(mid,tr,t))
                idx,gate=verdict(mid,cand,acc,maps)
                frames=[mid]
                for m in ['both','bothJoint']:
                    pred=mid.copy();keep=idx[gate[m]]
                    pred.reshape(-1,3)[keep]=cand.reshape(-1,3)[keep]
                    frames.append(pred)
                aa=endpoint(a,frames,flow[:,:,:2],t)
                bb=endpoint(b,frames,flow[:,:,2:],1-t)
                actual=np.array([round(cv.norm(im,seq[j],cv.NORM_L2SQR)) for im in frames])
                for i,m in enumerate(['base','both','bothJoint']):
                    assert actual[i]==prev[c,k,n,j,m]
                    log.writerow([c,k,n,j,m,aa[i],bb[i],actual[i]])
                print(c,k,n,j,*(np.round((e/e[0]-1)*100,4).tolist() for e in [aa,bb,actual]),flush=True)
                del acc
run()
