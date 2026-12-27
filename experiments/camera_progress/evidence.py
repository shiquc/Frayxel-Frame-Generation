"""Measure spatial support of saved endpoints, independent of interpolation. No search or fit."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tracks import *
def distances(x,y):
    return np.linalg.norm(x[:,None,:]-y[None,:,:],axis=2)
def analyze(pts,err):
    N=len(pts)
    v=pts[:,1]-pts[:,0]
    e=err[0]
    no=e>10
    anymiss=np.flatnonzero(no.any(1))
    ans=[]
    for i in range(0,len(anymiss),128):
        q=anymiss[i:i+128]
        a=distances(pts[q,0],pts[:,0])
        b=distances(pts[q,1],pts[:,1])
        r=np.maximum(a,b)
        r[np.arange(len(q)),q]=np.inf
        dv=distances(v[q],v)
        # Even an oracle trajectory cannot tell semantics, only if there is a similar local motion.
        good=dv<=2
        for radius in (16,32,64,128):
            near=r<=radius
            supported=near&good
            neighbors=supported.sum(1)
            witness=supported & (e.min(1)<=2)
            solid=supported & (e.max(1)<=2)
            broken=supported & (e.min(1)>10)
            for j in (0,1):
                ok=no[q,j]
                a1=ok&(e[q,1-j]>10)
                for name,key in [('all',ok),('double',a1)]:
                    ref=supported[key]
                    ns=neighbors[key]
                    nas=witness[key].sum(1);strong=solid[key].sum(1)
                    ans.append(dict(kind=name,r=radius,total=len(ns),support1=count(ns>=1),support3=count(ns>=3),
                              with1=count(nas>=1),with3=count(nas>=3),strict1=count(strong>=1),strict3=count(strong>=3),
                              allLost3=count((ns>=3)&(nas==0)),alone=count(ns==0),bad3=count(broken[key].sum(1)>=3)))
    return ans
def run():
    out=[]
    for c,s in [(1,'game'),(0,'radeon3')]:
        root=T/s
        for r in read(root/'cases.csv'):
            if not int(r['tracks']) or r['group']!='motion': continue
            key='_'.join(r[k] for k in ('clip','center','rank','gap'))
            with np.load(root/(key+'.npz')) as data:
                rows=analyze(data['pts'],data['baseerr'])
            if not rows:continue
            for tag,radius in sorted(set((x['kind'],x['r']) for x in rows)):
                f=[x for x in rows if (x['kind'],x['r'])==(tag,radius)]
                out.append(dict(card=c,clip=r['clip'],center=r['center'],gap=r['gap'],kind=tag,r=radius,**{k:sum(x[k] for x in f) for k in list(f[0])[2:]}))
    save('neighbors',out)
    for c in [1,0]:
        for tag in ['all','double']:
            for radius in (16,32,64,128):
                for skip in [False,True] if radius==64 else [False]:
                    rows=[x for x in out if x['card']==c and x['kind']==tag and x['r']==radius and not(skip and x['clip'].startswith('p'))]
                    print(c,tag,radius,'skip' if skip else 'all',*[k+'='+str(sum(x[k] for x in rows)) for k in list(out[0])[6:]])
if __name__=='__main__':run()
