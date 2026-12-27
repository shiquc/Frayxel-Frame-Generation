"""Offline SDR two-background matte diagnostic. No access to intermediate frames."""
import numpy as np, cv2 as cv, time
cv.setNumThreads(2)
def norm(a):return np.sqrt((a*a).sum(-1))
def peak(a):return np.maximum(np.maximum(abs(a[...,0]),abs(a[...,1])),abs(a[...,2]))
def signed(x,y):return cv.subtract(x,y,dtype=cv.CV_32F)
def intensity(x):return cv.cvtColor(x,cv.COLOR_RGB2GRAY)
def maximum(a,b):
    c=cv.split(cv.absdiff(a,b));return cv.max(c[0],cv.max(c[1],c[2]))
def grids(a,b,g):
    h,w=a.shape[:2]
    bg=[cv.medianBlur(z,5) for z in cv.split(g)]
    half=[];pairs=[]
    for src,dst,k in [(a,b,0),(b,a,2)]:
        dx,dy=[cv.resize(z,(g.shape[1]*4,g.shape[0]*4))[:h,:w] for z in bg[k:k+2]]
        u=dx+np.arange(w,dtype='f')[None,:];v=dy+np.arange(h,dtype='f')[:,None]
        est=cv.remap(dst,u,v,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
        valid=(u>=0)&(v>=0)&(u<=w-1)&(v<=h-1)
        mag=maximum(src,est);mag[~valid]=0
        c=cv.resize(signed(src,est),(w//2,h//2),interpolation=cv.INTER_AREA)
        half.append(c)
        pairs.append((est,mag,dx,dy))
    return pairs,half
def matches(a,b,pairs,half):
    # Independent residual pair search, no truth. A moving object's residual has the same sign on the two sides.
    h,w=a.shape[:2]
    X,E,vx,vy=pairs[0];Y,G,wx,wy=pairs[1]
    L,R=half
    tile=48
    hot=(E>30).astype('f')
    # Spatially supported endpoint differences, favor compact high contrast signals.
    support=cv.boxFilter(hot,-1,(5,5))
    activity=cv.integral(np.where(support>.20,cv.threshold(E,30,255,cv.THRESH_TOZERO)[1],0).astype('f'))
    tiles=[]
    for i in range(0,h,tile):
        for j in range(0,w,tile):
            u=min(h,i+tile);v=min(w,j+tile)
            s=activity[u,v]-activity[i,v]-activity[u,j]+activity[i,j]
            if s>1400:tiles.append((s,i,j,u,v))
    # Avoid pathological costs in highly dynamic frames.
    xs=[];ys=[];ds=[];conf=[]
    for s,i,j,u,v in sorted(tiles,reverse=True)[:144]:
        if min(u-i,v-j)<10:continue
        l=max(0,j//2-52);r=max(0,i//2-52)
        target=R[r:u//2+52,l:v//2+52]
        patch=L[i//2:u//2,j//2:v//2]
        cc=cv.matchTemplate(target,patch,cv.TM_CCORR_NORMED)
        _,score,_,(cx,cy)=cv.minMaxLoc(cc)
        if score<.19:continue
        cc[max(0,cy-2):cy+3,max(0,cx-2):cx+3]=-1
        gap=score-float(cc.max())
        if gap<.025:continue
        dx,dy=(cx+l)*2-j,(cy+r)*2-i
        # Include odd displacements.
        sub=a[i:u,j:v]
        best=(-1,None,None)
        for ex in [dx,dx-1,dx+1]:
            for ey in [dy,dy-1,dy+1]:
                if j+ex<0 or i+ey<0 or u+ey>h or v+ex>w:continue
                q=np.s_[i+ey:u+ey,j+ex:v+ex]
                c=maximum(sub,b[q])
                nz=((E[i:u,j:v]>24)&(G[q]>24))
                rank=float((nz*np.maximum(0,50-c.astype('f'))).sum())
                if rank>best[0]:best=(rank,ex,ey)
        if best[0]<300:continue
        dx,dy=best[1:]
        if dx*dx+dy*dy<4:continue
        yy,xx=np.nonzero(E[i:u,j:v]>18)
        x=xx+j;y=yy+i
        use=G[y+dy,x+dx]>18
        if use.sum()<12:continue
        xs.append(x[use]);ys.append(y[use])
        ds.append(np.tile([dx,dy],(use.sum(),1)))
        conf.append(np.full(use.sum(),min(1.,.5*score+.8*gap),dtype='f'))
    if not xs:return None
    x,y,d,cf=map(np.concatenate,[xs,ys,ds,conf])
    xx=x+d[:,0];yy=y+d[:,1]
    fa=np.column_stack([vx[y,x],vy[y,x]]);fb=-np.column_stack([wx[yy,xx],wy[yy,xx]])
    bg=(fa+fb)/2
    speed=norm(d-bg)
    keep=(speed>=4)&(norm(fa-fb)<=np.minimum(6,2+.08*speed))
    keep&=(peak(signed(a[y,x],b[y,x]))>7)&(peak(signed(a[yy,xx],b[yy,xx]))>7)
    if not keep.any():return None
    return x[keep],y[keep],d[keep],cf[keep],bg[keep]
def solve(A,B,X,Y):
    # F = A+k*(A-X) = B+l*(B-Y), alpha=1/(1+k), 0<=k,l<=4.
    u=A-X;v=B-Y;w=B-A
    dot=lambda p,q:(p*q).sum(-1)
    uu=dot(u,u);vv=dot(v,v);uv=dot(u,v);uw=dot(u,w);vw=dot(v,w)
    det=np.maximum(uu*vv-uv*uv,1)
    k=np.clip((vv*uw-uv*vw)/det,0,4);l=np.clip((uv*uw-uu*vw)/det,0,4)
    f=A+k[:,None]*u;g=B+l[:,None]*v
    col=(f+g)*.5
    err=peak(f-g)
    base=peak(w)
    fit=(det>.09*uu*vv)&(err<12)&(err+3<base)&(col.min(1)>=-8)&(col.max(1)<=263)
    fit&=(abs(1/(1+k)-1/(1+l))<.50)
    return fit,col.clip(0,255),err,1/(1+k),1/(1+l)
def fit_tracks(a,b,grid):
    h,w=a.shape[:2]
    pairs,small=grids(a,b,grid)
    track=matches(a,b,pairs,small)
    if track is None:return None
    x,y,d,cf,bg=track
    xx=x+d[:,0];yy=y+d[:,1]
    A,B,X,Y=[v.astype('f') for v in (a[y,x],b[yy,xx],pairs[0][0][y,x],pairs[1][0][yy,xx])]
    ray,C,r,aa,ab=solve(A,B,X,Y)
    err=peak(A-B)
    contrast=np.minimum(peak(A-X),peak(B-Y))
    hard=(err<=23)&(contrast>err+16)
    ray&=(contrast>=27)
    ok=ray|hard
    # Count nearby matching samples on the same candidate trajectory.
    mask=np.zeros((h,w),'f');mask[y,x]=ok
    density=cv.boxFilter(mask,-1,(5,5))[y,x]
    # Require a locally coherent silhouette. A duplicated correspondence is not evidence.
    ok&=density>=.28
    ids=yy*w+xx
    multi=np.bincount(ids[ok],minlength=w*h)
    ok&=multi[ids]==1
    if not ok.any():return None
    strength=.38*np.minimum(1,density/.55)+.25*cf+.19*np.minimum(1,contrast/75)+.18*(1-np.minimum(1,np.where(ray,r,err)/25))
    return tuple(t[ok] for t in (x,y,d,cf,bg,A,B,X,Y,hard,ray,C,aa,ab,strength))
