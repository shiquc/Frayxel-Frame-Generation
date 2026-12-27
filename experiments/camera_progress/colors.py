"""Audit the support of archived SDR RGB and FP16 grid readbacks. No shader/DLL runs."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tracks import *
import cv2 as cv
cv.setNumThreads(2)
STORE=D.parent/'frayxel-tiny-choice-075'
def peak(z):return np.maximum(np.maximum(z[:,0],z[:,1]),z[:,2])
def maxerr(c,x):return peak(np.abs(c-x))
def mag2(d):return d[:,0]*d[:,0]+d[:,1]*d[:,1]
def mag(d):return np.sqrt(mag2(d))
def sample(u,p):
    h,w=u.shape[:2]
    x=np.clip(p[:,0],0,w-1);y=np.clip(p[:,1],0,h-1)
    x0=x.astype('i4');y0=y.astype('i4')
    x1=np.minimum(x0+1,w-1);y1=np.minimum(y0+1,h-1)
    fx=(x-x0.astype('f'))[:,None];fy=(y-y0.astype('f'))[:,None]
    # A floating bilinear read on the archived grid, not a GPU texture emulator.
    def row(j):return u[j,x0]*(1-fx)+u[j,x1]*fx
    return row(y0)*(1-fy)+row(y1)*fy
def gather(g,a,b,p,t):
    h,w=a.shape[:2]
    def motion(q,side):return sample(g[:,:,side:side+2],(q+.5)*.25-.5)
    def source(s,t):
        start=p+t*motion(p,2-s)
        init=motion(start,s)
        step=p-t*init
        q=p-t*motion(step,s)
        v=motion(q,s)
        ok=(start[:,0]>=0)&(start[:,0]<=w-1)&(start[:,1]>=0)&(start[:,1]<=h-1)
        keep=ok&(mag(start-p)>mag(q-p)+1)&(mag2(start-step)<=mag2(q+t*v-p)+1)
        q[keep]=start[keep]
        r=q-np.floor(q)
        pos=q+(.6*np.minimum(.25*mag(q-p),1))[:,None]*r*(1-r)*(2*r-1)
        return pos,p+(p-pos)*((1-t)/t)
    l,lo=source(0,t);r,ro=source(2,1-t)
    return l,r,lo,ro
def evaluate(a,b,g,u,ref,j,n):
    h,w=a.shape[:2];t=np.float32(j/n)
    error=cv.absdiff(u,ref)
    peakmap=cv.max(cv.max(error[:,:,0],error[:,:,1]),error[:,:,2])
    y,x=np.nonzero(peakmap>32)
    result=dict(slot=j,pixels=h*w,bad=len(x),sse=round(cv.norm(u,ref,cv.NORM_L2SQR)))
    original=np.zeros(len(x),np.float32)
    # Match the archive definition of the moving-edge mask.
    gray=lambda z: cv.cvtColor(z,cv.COLOR_RGB2GRAY)
    mask=(cv.dilate(cv.Canny(gray(ref),60,140),np.ones((5,5),np.uint8))[y,x]>0)&(cv.absdiff(gray(a),gray(b))[y,x]>24)
    result['edge_bad']=count(mask)
    for start in range(0,len(x),120000):
        sl=slice(start,start+120000)
        ix=x[sl];iy=y[sl];p=np.stack([ix,iy],1).astype('f')
        l,r,lo,ro=gather(g,a,b,p,t)
        A,B,Y,U=[z[iy,ix].astype('f') for z in (a,b,ref,u)]
        ca,cb,da,db=sample(a,l),sample(b,r),sample(a,ro),sample(b,lo)
        raw=(1-t)*A+t*B
        def outside(a,l,h):return peak(np.maximum(l-a,a-h))
        def box(xs):return np.minimum.reduce(xs),np.maximum.reduce(xs)
        low,high=box([ca,cb,da,db,raw])
        orig=outside(U,low,high)
        min4,max4=box([ca,cb,da,db,U])
        min5,max5=np.minimum(low,U),np.maximum(high,U)
        min6,max6=np.minimum(min5,np.minimum(A,B)),np.maximum(max5,np.maximum(A,B))
        gap4=outside(Y,min4,max4);gap5=outside(Y,min5,max5);gap6=outside(Y,min6,max6)
        best=np.minimum.reduce([maxerr(c,Y) for c in (ca,cb,da,db)])
        top=gap6>18
        rel=mask[sl]
        def add(k,v):result[k]=result.get(k,0)+int(v)
        add('badSSE',np.sum((Y-U)**2,dtype=np.float64))
        for k,flag in [('outsideBase2',orig>2),('outsideBase8',orig>8),('warp4alone',gap4>18),('warpAndRaw',gap5>18),
                       ('outside16',gap6>16),('outside18',top),('outside24',gap6>24),('outside32',gap6>32),
                       ('oneTap16',best<=16),('edge_outside18',top&rel),('edge_oneTap16',(best<=16)&rel),
                       ('agreeWrong',(maxerr(ca,cb)<=16)&top),('edge_agreeWrong',(maxerr(ca,cb)<=16)&top&rel)]:
            add(k,count(flag))
        add('sseOutside18',np.sum((Y[top]-U[top])**2,dtype=np.float64))
        # Distance to stored source pixels around predicted positions. Identity not inferred from color.
        hit=np.zeros(len(ix),'?')
        for rad in (0,1,2,4):
            for q,src in ((l,a),(r,b)):
                idx=np.flatnonzero(top&~hit)
                if not len(idx):continue
                xx=np.rint(q[idx,0]).astype('i4');yy=np.rint(q[idx,1]).astype('i4')
                for dx in range(-rad,rad+1):
                    for dy in range(-rad,rad+1):
                        if max(abs(dx),abs(dy))<=rad//2 and rad:continue
                        c=src[(yy+dy).clip(0,h-1),(xx+dx).clip(0,w-1)]
                        hit[idx]|=maxerr(c,Y[idx])<=16
            add('local'+str(rad),count(hit))
            add('edge_local'+str(rad),count(hit&rel))
    return result
def run():
    out=[]
    for card in [1,0]:
        steps=[r for r in read(STORE/f'manifest-{card}.csv') if r['split'] in ('hd','test') and r['n']!='3']
        for i,r in enumerate(steps):
            key='_'.join(r[k] for k in ('clip','start','n'))
            if i%6==0:print(card,i,len(steps),key,flush=True)
            with np.load(STORE/str(card)/(key+'.npz')) as data:
                f=data['frames'];g=data['grid'];base=data['base']
                assert g.shape[:2]==tuple((i+3)//4 for i in f.shape[1:3])
                assert np.isfinite(g).all() and abs(g).max()<16384
                vals=[evaluate(f[0],f[-1],g,u,y,j,len(f)-1) for j,(u,y) in enumerate(zip(base,f[1:-1]),1)]
                assert sum(v['sse'] for v in vals)==int(r['sse'])
                for v in vals:
                    out.append(dict(card=card,split=r['split'],clip=r['clip'],start=r['start'],n=r['n'],**v))
                if i%6==0:save('palette',out)
    save('palette',out)
if __name__=='__main__':run()
