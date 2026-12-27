"""Check independent point coverage using recorded coordinates. No RGB prediction or new feature extraction."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from geometry import *
def faces(a,b):
    if len(a)<3:return np.empty((0,3),int),np.empty(0,bool)
    sub=cv.Subdiv2D((0,0,4096,4096))
    index={}
    for i in range(len(a)):index[sub.insert(tuple(map(float,a[i])))]=i
    triangles=[]
    for e in sub.getLeadingEdgeList().ravel():
        tri=[]
        for _ in range(3):
            tri.append(index.get(sub.edgeOrg(int(e))[0],-1))
            e=sub.getEdge(int(e),cv.SUBDIV2D_NEXT_AROUND_LEFT)
        if min(tri)>=0:triangles.append(tri)
    if not triangles:return np.empty((0,3),int),np.empty(0,bool)
    ids=np.array(triangles)
    x,y=a[ids],b[ids]
    trans=np.linalg.solve(x[:,1:]-x[:,:1],y[:,1:]-y[:,:1])
    sv=np.linalg.svd(trans,compute_uv=False)
    ok=(np.linalg.det(trans)>0)&(sv[:,0]<=2)&(sv[:,1]>=.5)
    return ids,ok
def lookup(a,b,p,t):
    # Only the output coordinate and held-in A/B point pairs are passed here.
    # No access to the source identity of the test query. Reject overlaps, flips, large deformations.
    ids,ok=faces(a,b)
    if not len(ids):return np.zeros(len(p),bool),np.zeros_like(p),np.zeros_like(p),np.zeros_like(p)
    x,y=a[ids],b[ids]
    mid=(1-t)*x+t*y
    delta=p[:,None,:]-mid[None,:,0,:]
    d=mid[:,1]-mid[:,0];e=mid[:,2]-mid[:,0]
    det=cross(d,e);valid=abs(det)>1e-7
    den=np.where(valid,det,1.)
    i=cross(delta,e)/den;j=cross(d,delta)/den
    inside=(i>=0)&(j>=0)&(i+j<=1)&valid
    tr=inside.argmax(1);ri=np.arange(len(p))
    covered=(inside.sum(1)==1)&ok[tr]
    u=i[ri,tr];v=j[ri,tr];w=np.column_stack([1-u-v,u,v])
    na=combine(w,x[tr]);nb=combine(w,y[tr])
    assert np.allclose(((1-t)*na+t*nb)[covered],p[covered],atol=.0001)
    nearest=norm(mid[tr]-p[:,None,:]).argmin(1)
    dr=(y-x)[tr,nearest]
    return covered,na,nb,dr
def record(c,k,z,j,kind,a,b,u,v,p,valid,xa,xb,near):
    t=j*.25
    def dist(x,y):
        return np.maximum(norm(x-a),norm(y-b)),norm((y-x)-(b-a))
    base,origspan=dist(u,v)
    nearest,nspan=dist(p-t*near,p+(1-t)*near)
    proj,span=dist(xa,xb)
    true=norm((1-t)*a+t*b-p)
    r=dict(clip=c,center=k,group=z,slot=j,anchors=kind,total=len(p),all10=count(base>10),covered=count(valid))
    for s,rpos,rspan in [('base',base,origspan),('near',nearest,nspan),('tri',proj,span)]:
        for name,mask in [('span10',rspan>10),('span2',rspan<=2),('pos10',rpos>10),('pos2',rpos<=2),
                         ('fix',(base>10)&(rpos<=2)),('harm',(base<=2)&(rpos>10)),('out10',(base>10)&(rpos<=10)),('in10',(base<=10)&(rpos>10))]:
            r[s+'_'+name]=count(valid&mask)
    r.update(linear10=count(valid&(true>10)),linear2=count(valid&(true<=2)),
             both10=count(valid&(norm(u-a)>10)&(norm(v-b)>10)),triWins=count(valid&(proj<base)),triLoses=count(valid&(proj>base)))
    return r
def run():
    out=[]
    for f in sorted((D.parent/'frayxel-phase084/checked1').glob('points_*.csv')):
        data=read(f)
        c,k,z=f.stem.split('_')[1:]
        pair=list((T/'game').glob(f'{c}_{k}_*_4.npz'))
        for j in (1,2,3):
            def mat(side):return np.array([[float(r[q]) for q in ('ax','ay','bx','by','x','y','sx','sy')] for r in data if r['side']==side and r['method']=='base' and r['slot']==str(j)])
            a,b,p,u=np.split(mat('a'),4,axis=1)
            v=mat('b')[:,6:];p=np.rint(p)
            fold=np.random.default_rng(42).permutation(len(a))%5
            cov=np.zeros(len(a),bool);xa=np.zeros_like(a);xb=np.zeros_like(b);near=np.zeros_like(b)
            for l in range(5):
                q=fold==l
                cov[q],xa[q],xb[q],near[q]=lookup(a[~q],b[~q],p[q],j*.25)
            out.append(record(c,k,z,j,'split',a,b,u,v,p,cov,xa,xb,near))
            if pair:
                assert len(pair)==1
                with np.load(pair[0]) as npz:
                    pts=npz['pts'].astype('d')
                    # endpoint-only archive. Separate detector, same footage. Do not select by held-out identity.
                    out.append(record(c,k,z,j,'endpoints',a,b,u,v,p,*lookup(pts[:,0],pts[:,1],p,j*.25)))
    save('projected',out)
    result=[]
    for kind in ['split','endpoints']:
        data=[r for r in out if r['anchors']==kind]
        for scope in ['all','without19','noPubg','fast','old','motion']+sorted(set(r['clip'] for r in data)):
            g=[r for r in data if scope=='all' or scope=='without19' and r['clip']!='19' or scope=='noPubg' and not r['clip'].startswith('p') or scope==r['group'] or scope==r['clip']]
            if not len(g):continue
            ag=dict(anchors=kind,scope=scope,frames=len(g),win10=sum(r['tri_pos10']<r['base_pos10'] for r in g),loss10=sum(r['tri_pos10']>r['base_pos10'] for r in g),
                 **{k:sum(i[k] for i in g) for k in list(g[0])[5:]})
            if scope in ('all','without19'): print(ag)
            result.append(ag)
    save('projected_summary',result)
if __name__=='__main__':run()
