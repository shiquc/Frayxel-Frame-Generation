import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from v2 import *
with devices(0,['base','reuse'],True) as ds,devices(0,['meter']) as dev,(D/'location.csv').open('x',newline='') as f:
    log=csv.writer(f)
    log.writerow('tag slot changed old added other white_possible eg_xy a b old_out new_out'.split())
    for tag,a,b in selected():
        x,y=[render(g,a,b,6) for g in ds.values()]
        if np.array_equal(x,y):continue
        mask=render(dev['meter'],a,b,3)[0]
        for i,(o,u) in enumerate(zip(x,y),1):
            idx=np.nonzero(o.view('i4')[:,:,0]!=u.view('i4')[:,:,0])
            if not len(idx[0]):continue
            m=mask[idx];c0=(m[:,0]!=0).sum();c1=(m[:,1]!=0).sum()
            white=(np.minimum(a[idx],b[idx])[:,:3].min(1)>=217).sum()
            p=idx[0][0],idx[1][0]
            r=[tag,i,len(m),c0,c1,len(m)-c0-c1,white,str([int(p[1]),int(p[0])]),*[v[p][:3].tolist() for v in (a,b,o,u)]]
            log.writerow(r)
            print(r,flush=True)
