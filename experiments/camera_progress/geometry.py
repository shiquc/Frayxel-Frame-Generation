"""Cross-check archival tracks only. No synthetic images, no new GPU work or labels, no trained weights."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tracks import *
import cv2 as cv
cv.setNumThreads(1)
def norm(u):return np.linalg.norm(u,axis=-1)
def cross(a,b):return a[...,0]*b[...,1]-a[...,1]*b[...,0]
def weights(p,tri):
    a=tri[:,0];b=tri[:,1]-a;c=tri[:,2]-a
    det=cross(b,c)
    ok=np.abs(det)>1.e-7
    denom=np.where(ok,det,1.)
    u=cross(p-a,c)/denom
    v=cross(b,p-a)/denom
    w=np.column_stack((1-u-v,u,v))
    return w,ok&(w.min(1)>=-1e-5)
def combine(w,x):return np.einsum('ij,ijk->ik',w,x)
def triangle(a,b):
    # Random five-fold split solely for measuring spatial dependence, not selecting methods.
    n=len(a)
    fold=np.random.default_rng(42).permutation(n)%5
    ids=np.full((n,3),-1,dtype=int)
    for f in range(5):
        sub=cv.Subdiv2D((0,0,4096,4096))
        index={}
        for i in np.flatnonzero(fold!=f):
            idx=sub.insert(tuple(map(float,a[i])))
            assert idx not in index
            index[idx]=i
        for j in np.flatnonzero(fold==f):
            flag,e,_=sub.locate(tuple(map(float,a[j])))
            if flag not in (cv.SUBDIV2D_PTLOC_INSIDE,cv.SUBDIV2D_PTLOC_ON_EDGE):continue
            vertex=[]
            for k in range(3):
                vertex.append(index.get(sub.edgeOrg(e)[0],-1));e=sub.getEdge(e,cv.SUBDIV2D_NEXT_AROUND_LEFT)
            ids[j]=vertex
    idx=np.flatnonzero(ids.min(1)>=0)
    ids=ids[idx]
    assert np.all(fold[ids]!=fold[idx,None])
    x=a[ids];y=b[ids]
    w,ok=weights(a[idx],x)
    assert ok.all() and np.allclose(combine(w,x),a[idx],atol=.0001)
    p=x[:,1:]-x[:,:1];q=y[:,1:]-y[:,:1]
    transform=np.linalg.solve(p,q)
    sv=np.linalg.svd(transform,compute_uv=False)
    shape=(np.linalg.det(transform)>0)&(sv[:,1]>=.5)&(sv[:,0]<=2)
    estimate=combine(w,y)
    k=np.argmin(norm(x-a[idx,None]),axis=1)
    near=(y-x)[np.arange(len(k)),k]+a[idx]
    dist=norm(estimate-b[idx])
    dist0=norm(near-b[idx])
    return idx,ids,w,shape,dist,dist0
def scores(e,e0,ok):
    return dict(inside=len(ok),good=count(ok),ep2=count((e<=2)&ok),ep10=count((e>10)&ok),
                near2=count((e0<=2)&ok),near10=count((e0>10)&ok),
                med=float(np.median(e[ok])) if ok.any() else '',medNear=float(np.median(e0[ok])) if ok.any() else '')
def archive():
    results=[]
    for r in read(T/'game/cases.csv'):
        if r['group']!='motion' or int(r['tracks'])==0:continue
        path='_'.join(r[k] for k in ('clip','center','rank','gap'))+'.npz'
        with np.load(T/'game'/path) as f:
            xy=f['pts'].astype('d')
        a,b=xy[:,0],xy[:,1]
        idx,ids,w,valid,e,e0=triangle(a,b)
        for card,sd in [(1,'game'),(0,'radeon3')]:
            with np.load(T/sd/path) as f:
                assert np.array_equal(f['pts'],xy)
                err=f['baseerr'][0]
            for scope,g in [('all',np.ones(len(a),bool)),('double',err.min(1)>10),('correct',err.max(1)<=2),
                            ('large',err.max(1)>10)]:
                sub=g[idx]
                vals=scores(e[sub],e0[sub],valid[sub])
                results.append(dict(card=card,clip=r['clip'],center=r['center'],gap=r['gap'],scope=scope,total=count(g),**vals))
    save('pair_triangles',results)
    for scope in ('all','double','correct','large'):
        for name in ('all','noPubg'):
            g=[r for r in results if r['card']==1 and r['scope']==scope and (name=='all' or not r['clip'].startswith('p'))]
            print('pair',scope,name,*[k+'='+str(sum(i[k] for i in g)) for k in list(results[0])[5:-2]])
def five():
    out=[]
    for f in sorted((D.parent/'frayxel-phase084/checked1').glob('points_*.csv')):
        data=read(f)
        c,k,z=f.stem.split('_')[1:]
        for j in (1,2,3):
            def mat(side):return np.array([[float(r[q]) for q in ('ax','ay','bx','by','x','y','sx','sy')] for r in data if r['side']==side and r['method']=='base' and r['slot']==str(j)])
            a,b,p,u=np.split(mat('a'),4,axis=1)
            v=mat('b')[:,6:]
            if j==1:idx,ids,w,valid,e,e0=triangle(a,b)
            t=j*.25
            hard=(norm(u-a)>10)&(norm(v-b)>10)
            ref=p[idx]
            measured=norm(combine(w,p[ids])-ref)
            linear=norm(combine(w,(1-t)*a[ids]+t*b[ids])-ref)
            exact=norm((1-t)*a[idx]+t*b[idx]-ref)
            # At a real feature's nearest pixel, inspect barycentric coordinates on the corresponding linear triangle.
            wi,cover=weights(np.rint(ref),(1-t)*a[ids]+t*b[ids])
            ax=combine(wi,a[ids]);bx=combine(wi,b[ids])
            span=norm((bx-ax)-(b[idx]-a[idx]))
            spanBase=norm((v[idx]-u[idx])-(b[idx]-a[idx]))
            pos=np.maximum(norm(ax-a[idx]),norm(bx-b[idx]))
            old=np.maximum(norm(u[idx]-a[idx]),norm(v[idx]-b[idx]))
            for name,g in [('all',np.ones(len(a),bool)),('hard',hard)]:
                sel=g[idx];good=sel&valid;covered=good&cover
                out.append(dict(clip=c,center=k,group=z,slot=j,scope=name,total=count(g),**scores(e[sel],e0[sel],valid[sel]),
                    transfer2=count(good&(measured<=2)),transfer10=count(good&(measured>10)),
                    linear2=count(good&(linear<=2)),linear10=count(good&(linear>10)),
                    exact2=count(good&(exact<=2)),exact10=count(good&(exact>10)),
                    cover=count(covered),span2=count(covered&(span<=2)),span10=count(covered&(span>10)),
                    baseSpan2=count(covered&(spanBase<=2)),baseSpan10=count(covered&(spanBase>10)),
                    nearSource=count(covered&(pos<=2)),baseNearSource=count(covered&(old<=2)),
                    farSource=count(covered&(pos>10)),baseFarSource=count(covered&(old>10)),
                    medTransfer=round(float(np.median(measured[good])),4) if good.any() else '',
                    medLin=round(float(np.median(linear[good])),4) if good.any() else ''))
    save('five_triangles',out)
    for scope in ('all','hard'):
        for tag in ('all','no19','noPubg','old','motion','fast'):
            g=[r for r in out if r['scope']==scope and (tag=='all' or tag=='no19' and r['clip']!='19' or tag=='noPubg' and not r['clip'].startswith('p') or tag==r['group'])]
            print('five',scope,tag,*[k+'='+str(sum(i[k] for i in g)) for k in list(out[0])[5:-2] if not k.startswith('med')])
if __name__=='__main__':archive();five()
