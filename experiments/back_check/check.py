"""Independent small-array check of the endpoint operator and the single-pixel counterfactual."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from signals import *
def explicit(src,mid,disp,t):
    h,w=src.shape[:2]
    y,x=np.indices((h,w),dtype='f')
    x=x+np.float32(t)*disp[:,:,0];y=y+np.float32(t)*disp[:,:,1]
    valid=(x>=0)&(x<=w-1)&(y>=0)&(y<=h-1)
    x=x[valid].astype('d');y=y[valid].astype('d')
    u=x.astype('i');v=y.astype('i');fx=x-u;fy=y-v
    points=[(v,u,(1-fx)*(1-fy)),(v,(u+1).clip(0,w-1),fx*(1-fy)),((v+1).clip(0,h-1),u,(1-fx)*fy),((v+1).clip(0,h-1),(u+1).clip(0,w-1),fx*fy)]
    pred=sum(mid[yy,xx]*q[:,None] for yy,xx,q in points)
    e=pred-src[valid]
    mass=np.zeros((h,w));err=mass.copy()
    for yy,xx,q in points:
        np.add.at(mass,(yy,xx),q)
        np.add.at(err,(yy,xx),q*abs(e).max(1))
    return (e*e).sum(),mass,err
def verify():
    rng=np.random.default_rng(930)
    h,w=13,19;a,b,mid=rng.integers(0,256,(3,h,w,3),'u1')
    max1=max2=0;tests=0
    for t in [.25,.5,2/3,.75]:
        for f in [np.zeros((h,w,4),'f'),rng.integers(-48,49,(h,w,4)).astype('f')/8]:
            ac,risk=reconstruction(a,b,mid,f,t)
            gain,support=exact(ac,np.arange(w*h),a.reshape(-1,3).astype('f')-mid.reshape(-1,3))
            tot=np.zeros_like(risk,dtype='d');mass=tot.copy()
            for j,(src,beta) in enumerate([(a,t),(b,1-t)]):
                d=f[:,:,2*j:2*j+2]
                base,m,e=explicit(src,mid,d,beta)
                tot+=e;mass+=m
                np.testing.assert_allclose(support[j],m.ravel(),atol=1e-6)
                for i in rng.choice(w*h,40,replace=False):
                    pos=divmod(i,w)
                    test=mid.copy();test[pos]=a[pos]
                    after=explicit(src,test,d,beta)[0]
                    max2=max(max2,abs((base-after)-gain[j,i]))
                    tests+=1
            max1=max(max1,abs(risk-tot/np.maximum(mass,1e-5)).max())
    print('single-pixel tests',tests,'max risk deviation',max1,'max SSE gain deviation',max2)
    assert max1<.002 and max2<.3
verify()
