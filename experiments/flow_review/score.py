from pathlib import Path
import sys,csv,time
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D))
import numpy as np
from inventory import read
def manifest():
    rows=read(D/'source.csv')
    out=[]
    for r in rows:
        n,k,c=int(r['n']),int(r['start']),r['clip']
        for j in range(1,n+1-1):
            out.append((r['game'],r['group'],c,k,n,j,D/'cache'/f'{c}_{k}_{n}_{j}.npz'))
    assert len(out)==300 and len({v[-1] for v in out})==300
    return out
def load(p):
    with np.load(p) as z:
        x=z['x'];y=z['y']
    assert x.shape[:2]==y.shape[:2] and x.shape[2]==25
    return x,y.reshape(-1,6).astype('d')
def transform(x,ids=None):
    # Same transform and model class for every arm. Last block is displaced by half an image as a placebo.
    h,w,d=x.shape
    if ids is None:ids=np.arange(h*w)
    other=((ids//w+h//2)%h)*w+(ids%w+w//2)%w
    x=x.reshape(-1,d)
    a=np.log1p(x[ids])
    b=np.log1p(x[other,16:])
    def expand(t):
        return np.concatenate((t,t*t,t*a[:,0:1],t*a[:,2:3]),axis=1)
    # Drop redundant products in the base matrix.
    base=expand(a[:,:16])
    base=np.delete(base,[32,48,50],axis=1)
    return np.hstack((base,expand(a[:,16:]),expand(b))).astype('f')
methods={'now':np.arange(61),'history':np.arange(97),'shift':np.r_[0:61,97:133]}
def train(rows):
    # Sufficient statistics per game. Withhold the entire game over all clips and multipliers.
    dims=133
    acc={}
    rng=np.random.default_rng(840527)
    for game,group,c,k,n,j,p in rows:
        x,y=load(p)
        ids=rng.choice(len(y),size=min(len(y),2048),replace=False)
        z=transform(x,ids)
        # Unit weight per image apart from partial border tiles.
        design=np.column_stack((np.ones(len(ids),'f'),z,y[ids,1]/y[ids,0])).astype('d')
        design*=np.sqrt(y[ids,0]/64)[:,None]
        if game not in acc:acc[game]=np.zeros((dims+2,dims+2))
        acc[game]+=design.T@design
    models={}
    for g in acc:
        gram=sum(a for key,a in acc.items() if key!=g)
        assert len(acc)==11
        norm=gram/gram[0,0]
        mean=norm[0,1:]
        cov=norm[1:,1:]-np.outer(mean,mean)
        for name,i in methods.items():
            scatter=cov[np.ix_(i,i)]
            # Fixed ridge on standardized features, no test-set tuning.
            scatter+=np.diag(.01*np.maximum(scatter.diagonal(),1e-8))
            w=np.linalg.solve(scatter,cov[i,-1])
            coef=np.zeros(dims+1,'d');coef[0]=mean[-1]-mean[i]@w
            coef[i+1]=w
            models[g,name]=coef
        print('held',g,'train',round(gram[0,0]),flush=True)
    return models
def select(x,area,fraction):
    target=area.sum()*fraction
    if area.min()==area.max():
        pos=max(0,len(x)-int(np.ceil(len(x)*fraction)))
        cut=np.partition(x,pos)[pos]
    else:
        order=np.argsort(x)[::-1]
        cut=x[order[np.searchsorted(np.cumsum(area[order]),target)]]
    tie=x==cut
    hi=x>cut
    alpha=(target-area[hi].sum())/area[tie].sum()
    assert -1e-6<=alpha<=1+1e-6
    return hi+tie*alpha
def score():
    rows=manifest()
    models=train(rows)
    earlier={}
    for folder in (D.parent/'frayxel-reconstruct084/full').glob('1-*'):
        for r in read(folder/'rank.csv'):
            if r['zone']=='all' and r['method']=='photo' and r['group'] in ('hd','test'):
                earlier[r['clip'],int(r['start']),int(r['n']),int(r['slot'])]=float(r['hit_bad'])
    checks=0
    with (D/'scores.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow('game group clip start n slot fraction method area bad extra missing sse jump selected hit_bad hit_extra hit_missing hit_sse hit_jump swapped gain_bad lose_bad'.split())
        for it,(game,group,c,k,n,j,p) in enumerate(rows):
            x,y=load(p)
            z=transform(x)
            co=np.column_stack([models[game,m] for m in methods])
            pred=z@co[1:].astype('f')+co[0]
            signals={'photo':x[:,:,0].ravel(),'delta':x[:,:,16].ravel(),**dict(zip(methods,pred.T))}
            assert np.isfinite(pred).all()
            total=y.sum(0)
            for fraction in [.20,.05]:
                sel={m:select(a,y[:,0],fraction) for m,a in signals.items()}
                for m,q in sel.items():
                    hits=q@y
                    assert abs(hits[0]/total[0]-fraction)<1e-8
                    if fraction==.20 and m=='photo' and group!='six':
                        assert abs(hits[1]-earlier[c,k,n,j])<.001,(p,hits[1],earlier[c,k,n,j])
                        checks+=1
                    diff=q-sel['now']
                    swapped=np.maximum(0,diff)@y[:,:2]
                    loss=np.maximum(0,-diff)@y[:,1]
                    writer.writerow([game,group,c,k,n,j,fraction,m,*total.astype('i8'),*hits.round(5),*swapped.round(5),round(loss,5)])
            if it%60==0:print('scored',it,flush=True)
    print('photo checks',checks,flush=True)
    assert checks==200
if __name__=='__main__':score()
