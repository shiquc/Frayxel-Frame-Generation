from pathlib import Path
import ctypes as ct
import cv2 as cv, numpy as np,time
D=Path(__file__).resolve().parent
cv.setNumThreads(2)
dll=ct.CDLL(str(D/'search.dll'))
ip=ct.c_int
pp=ct.c_void_p
dll.search.argtypes=[pp]*5+[ip,ip,pp,pp,ip,ip,pp]
dll.search.restype=None
def edges(src):
    g=cv.cvtColor(src,cv.COLOR_RGB2GRAY)
    c=cv.Canny(g,60,140)
    z=cv.GaussianBlur(g,(5,5),1)
    vx=cv.Sobel(z,cv.CV_32F,1,0)
    vy=cv.Sobel(z,cv.CV_32F,0,1)
    mag=cv.magnitude(vx,vy)
    vec=np.stack((vx,vy),axis=2)/np.maximum(1,mag[...,None])
    return c,mag,vec
def paths_for(a,b,cell=8):
    h,w=a.shape[:2]
    e,mag,na=edges(a)
    change=cv.absdiff(a,b).max(2)
    # Each source cell contributes its strongest changed anchor on a connected Canny curve.
    contours,_=cv.findContours(e,cv.RETR_LIST,cv.CHAIN_APPROX_NONE)
    contours=[p[:,0,:] for p in contours if len(p)>=17]
    if not contours:return
    sizes=np.array(list(map(len,contours)),np.int32)
    start=np.cumsum(sizes)-sizes
    xy=np.concatenate(contours)
    x,y=xy.T
    ok=(x>=11)&(y>=11)&(x<w-11)&(y<h-11)&(change[y,x]>=12)&(mag[y,x]>=15)
    ix=np.flatnonzero(ok)
    if not len(ix):return
    gw=(w+cell-1)//cell
    tile=(y[ix]//cell)*gw+x[ix]//cell
    rank=mag[y[ix],x[ix]]*np.minimum(1,change[y[ix],x[ix]].astype('f')/64)
    order=np.lexsort((-rank,tile))
    keep=order[np.r_[True,np.diff(tile[order])!=0]]
    idx=ix[keep]
    tid=tile[keep]
    ci=np.searchsorted(start,idx,side='right')-1
    offset=(idx-start[ci])[:,None]+np.arange(-8,9,2)
    loc=xy[start[ci,None]+offset%sizes[ci,None]]
    assert abs(loc-xy[idx,None,:]).max()<=8
    paths=np.ascontiguousarray(loc[:,:,0]+w*loc[:,:,1],dtype='i')
    anchor=np.ascontiguousarray(paths[:,4])
    eb,_,nb=edges(b)
    out=np.empty((len(anchor),8),'i')
    raw=lambda t:t.ctypes.data
    assert a.flags.c_contiguous and b.flags.c_contiguous and a.dtype==b.dtype==np.uint8
    dll.search(raw(a),raw(b),raw(eb),raw(na),raw(nb),w,h,raw(paths),raw(anchor),len(anchor),112,raw(out))
    # Fixed support for all controls. Include changed pixels up to 3 px from an edge.
    ids=np.full(gw*((h+cell-1)//cell),-1,'i')
    ids[tid]=np.arange(len(tid))
    ys,xs=np.nonzero((cv.dilate(e,np.ones((7,7),'u1'))!=0)&(change>=8))
    j=ids[(ys//cell)*gw+xs//cell]
    use=j>=0
    xs=xs[use].astype('i');ys=ys[use].astype('i');j=j[use]
    # Deterministic permutation keeps the empirical motion distribution, discards location.
    perm=np.random.default_rng(8409).permutation(len(anchor))
    return xs,ys,j,xy[idx],na[y[idx],x[idx]],out,perm
def proposals(p,grid):
    x,y,j,center,normal,out,perm=p
    gh,gw=grid.shape[:2]
    tangent=normal[:,::-1]*np.array([-1,1],'f')
    def lookup(q):
        i=np.rint(q).astype('i')//4
        return np.rint(grid[i[...,1].clip(0,gh-1),i[...,0].clip(0,gw-1),:2]).astype('i')
    def sides(n,t,sign):
        q=center[:,None,:]+sign*7*n[:,None,:]+np.array([-3,0,3])[None,:,None]*t[:,None,:]
        v=lookup(q)
        return np.sort(v,axis=1)[:,1][j]
    g=np.rint(grid[y//4,x//4,:2]).astype('i')
    def search(k,link):
        return np.where(out[link,4*k+3,None]>0,out[link,4*k:4*k+2],g)
    return {'G':g,'L':sides(normal,tangent,-1),'R':sides(normal,tangent,1),
            'U':sides(tangent,normal,-1),'V':sides(tangent,normal,1),
            'C':search(0,j),'P':search(1,j),'X':search(0,perm[j])}
GROUPS={'grid':'G','side':'GLR','along':'GUV','chainOnly':'C','patchOnly':'P',
        'square':'GLRP','chain':'GLRC','tangent':'GUVC','shuffled':'GLRX'}
def transport(a,b,x,y,d):
    h,w=a.shape[:2]
    u=x+d[:,0];v=y+d[:,1]
    ok=(u>=0)&(v>=0)&(u<w)&(v<h)
    x=x[ok];y=y[ok];u=u[ok];v=v[ok];d=d[ok]
    src=a[y,x].astype('i');dst=b[v,u].astype('i')
    delta=abs(src-dst)
    # Endpoint agreement at the central pixel and its four neighbors.
    peak=delta.max(1)
    score=delta.sum(1,dtype='i')
    for dx,dy in [(0,1),(1,0),(-1,0),(0,-1)]:
        p=a[(y+dy).clip(0,h-1),(x+dx).clip(0,w-1)].astype('i')
        q=b[(v+dy).clip(0,h-1),(u+dx).clip(0,w-1)]
        score+=abs(p-q).sum(1,dtype='i')
    cost=score+peak*5
    return x,y,d,src,dst,cost
def project(tr,t,w):
    x,y,d,src,dst,cost=tr
    dest=x+w*y+np.rint(d[:,0]*t).astype('i')+w*np.rint(d[:,1]*t).astype('i')
    rgb=np.rint((1-t)*src+t*dst).astype('i')
    return dest,rgb,cost
