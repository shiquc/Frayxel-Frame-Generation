from matte import *
def seam(x,y,d,strength,rays,change,usable,w,h):
    # Track motion in the coordinates of A. Potts energy, ICM in red/black order.
    # Allowed temporal label sequences are constants or exactly one source switch.
    m,n=change.shape
    patterns=np.array([[0]*n,[1]*n]+[[k]*j+[1-k]*(n-j) for j in range(1,n) for k in (0,1)],'f')
    ids=np.full((h+2,w+2),-1,np.int32)
    ids[y+1,x+1]=np.arange(m)
    neighbors=np.array([ids[y+1+v,x+1+u] for v,u in [(0,1),(0,-1),(1,0),(-1,0)]]).T
    valid=(neighbors>=0)&(norm(d[:,None,:]-d[neighbors])<=1.5)
    weight=np.where(valid,.052,.029).astype('f')
    shock=np.clip(change/120,0,1)
    # High-disagreement cut boundaries are costly. Lower the confidence of ray extrapolations.
    unary=.62-strength[:,None]+.095*shock+.035*rays[:,None]+100*(~usable)
    smooth=weight[:,:,None]*(.4+.6*shock[:,None,:])
    label=(unary<0).astype('f')
    for it in range(3):
        for k in [0,1]:
            idx=np.flatnonzero((x+y)%2==k)
            nei=label[neighbors[idx]]*valid[idx,:,None]
            diff=unary[idx]+(smooth[idx]*(1-2*nei)).sum(1)
            cost=diff@patterns.T
            cost[:,2:]+=.075
            label[idx]=patterns[cost.argmin(1)]
    assert np.all((np.diff(label,axis=1)!=0).sum(1)<=1)
    return label.astype(bool)&usable
def prepare(a,b,base,tr):
    h,w=a.shape[:2]
    x,y,d,cf,bg,A,B,X,Y,hard,ray,C,aa,ab,strength=tr
    n=len(base)+1;layers=[]
    for j,u in enumerate(base,1):
        t=j/n
        px=x+np.rint(d[:,0]*t).astype(int);py=y+np.rint(d[:,1]*t).astype(int)
        ids=py*w+px
        ok=np.bincount(ids,minlength=w*h)[ids]==1
        old=u[py,px].astype('f')
        # Use exposed background if both source samples agree, otherwise keep the SDK as underlay.
        ax=px-np.rint(bg[:,0]*t).astype(int);ay=py-np.rint(bg[:,1]*t).astype(int)
        bx=px+np.rint(bg[:,0]*(1-t)).astype(int);by=py+np.rint(bg[:,1]*(1-t)).astype(int)
        inbounds=(np.minimum(ax,bx)>=0)&(np.minimum(ay,by)>=0)&(np.maximum(ax,bx)<w)&(np.maximum(ay,by)<h)
        back0=a[ay.clip(0,h-1),ax.clip(0,w-1)].astype('f')
        back1=b[by.clip(0,h-1),bx.clip(0,w-1)].astype('f')
        under=np.where((inbounds&(peak(back0-back1)<23))[:,None],back0*(1-t)+back1*t,old)
        alpha=(aa*(1-t)+ab*t)[:,None]
        direct=A*(1-t)+B*t
        matte=np.where(ray[:,None],C*alpha+(1-alpha)*under,direct)
        # Keep the existing foreground if the two inputs already support a fixed stroke here.
        fixed=(peak(signed(a[py,px],b[py,px]))<=2)&(peak(old-a[py,px])<=3)
        # Even on a stationary background, a newly crossing supported foreground may be real.
        ok&=~(fixed&(strength<.61))
        layers.append((px,py,old,direct,matte,ok))
    return layers
def place(tr,base,layers,label,mode):
    x,y,d,cf,bg,A,B,X,Y,hard,ray,C,aa,ab,strength=tr
    out=base.copy()
    h,w=base.shape[1:3];n=len(out)+1
    for j,(px,py,old,direct,matte,ok) in enumerate(layers):
        take=label[:,j]&ok
        t=(j+1)/n
        # Eliminate old copies only if the new placement was accepted. Reject conflicting cleanup sites.
        for sx,sy,beta,opposite,fg in [(x,y,t,X,A),(x+d[:,0],y+d[:,1],t-1,Y,B)]:
            qx=sx+np.rint(beta*bg[:,0]).astype(int);qy=sy+np.rint(beta*bg[:,1]).astype(int)
            good=take&(qx>=0)&(qx<w)&(qy>=0)&(qy<h)&(np.maximum(abs(px-qx),abs(py-qy))>=2)
            qi=np.flatnonzero(good)
            if not len(qi):continue
            g=qy[qi]*w+qx[qi]
            visible=np.bincount(g,minlength=w*h)[g]==1
            cur=base[j,qy[qi],qx[qi]].astype('f')
            line=fg[qi]-opposite[qi];err=cur-opposite[qi]
            ratio=(err*line).sum(1)/np.maximum((line*line).sum(1),1)
            keep=visible&(ratio>.15)&(ratio<1.1)&(peak(err-ratio[:,None]*line)<10)
            idx=qi[keep]
            out[j,qy[idx],qx[idx]]=opposite[idx]
        color=direct if mode=='direct' else matte
        out[j,py[take],px[take]]=np.rint(color[take]).clip(0,255).astype('u1')
    return out
def process(a,b,g,base):
    start=time.perf_counter()
    tr=fit_tracks(a,b,g) if np.max(g)<16000 else None
    if tr is None:
        return {k:base for k in ('direct','plain','matte','seam')},[0,0,0,0,0,(time.perf_counter()-start)*1000,0,0]
    lt=prepare(a,b,base,tr)
    x,y,d,cf,bg,A,B,X,Y,hard,ray,C,aa,ab,strength=tr
    valid=np.column_stack([r[5] for r in lt])
    diff=np.column_stack([peak(r[2]-r[4]) for r in lt])
    build=time.perf_counter()
    cut=seam(x,y,d,strength,ray,diff,valid,a.shape[1],a.shape[0])
    begin=time.perf_counter()
    out={'seam':place(tr,base,lt,cut,'seam')}
    end=time.perf_counter()
    out.update(direct=place(tr,base,lt,valid&hard[:,None],'direct'),plain=place(tr,base,lt,valid,'direct'),matte=place(tr,base,lt,valid,'matte'))
    return out,[len(x),ray.sum(),valid.sum(),cut.sum(),(ray[:,None]&cut).sum(),(build-start)*1000,(begin-build)*1000,(end-begin)*1000]
