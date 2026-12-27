"""One chance per common source. Also checks the C++ scorer independently on each fixed ROI."""
from pathlib import Path
import sys,inspect,csv
sys.path.insert(0,str(Path(__file__).resolve().parent))
from probe import *
import matte
def earlier(a,b,grid):
    # Capture the exact stage used in the previous upper bound without editing the code.
    v=[]
    lineno=next(i for i,r in enumerate(inspect.getsource(matte).splitlines(),1) if r.strip().startswith('keep=(speed'))
    def watch(frame,event,arg):
        if frame.f_code==matte.matches.__code__ and event=='line' and frame.f_lineno==lineno:
            v.extend(frame.f_locals[m].astype('i') for m in ['x','y','d'])
        return watch
    args=matte.grids(a,b,grid)
    sys.settrace(watch)
    try:matte.matches(a,b,*args)
    finally:sys.settrace(None)
    return v
def score(pr,gt,base,box):
    x,y,width,height=box;w=gt.shape[1]
    sl=np.s_[y:y+height,x:x+width]
    truth=gt[sl].reshape(-1,3).astype('i8')
    orig=base[sl].reshape(-1,3).astype('i8')
    err=lambda z:((z-truth)**2).sum(1)
    old=err(orig)
    index,rgb,cost=pr
    u=index%w-x;v=index//w-y
    keep=(u>=0)&(u<width)&(v>=0)&(v<height)
    dst=v[keep]*width+u[keep];c=rgb[keep];q=cost[keep]
    best=old.copy()
    np.minimum.at(best,dst,((c-truth[dst])**2).sum(1))
    select=q.argsort(kind='stable')
    win=select[np.unique(dst[select],return_index=True)[1]]
    blind=orig.copy();use=win[q[win]<=160]
    blind[dst[use]]=c[use]
    allc=orig.copy();allc[dst[win]]=c[win]
    blocks=old-err(allc)
    mat=blocks.reshape(height,width)
    summed=np.add.reduceat(np.add.reduceat(mat,np.arange(0,height,8),axis=0),np.arange(0,width,8),axis=1)
    return [len(dst),len(win),old.sum(),(old-best).sum(),(old-err(blind)).sum(),int(np.any(blind!=orig,axis=1).sum())],summed
def run():
    root=D/'full'
    saved={}
    for folder in root.glob('1-*'):
        for r in read(folder/'scores.csv'):
            if r['zone']!='all':saved[r['zone'],int(r['slot']),r['method']]=r
    assert len(saved)==108
    with device(1) as g,(root/'common.csv').open('x',newline='') as f:
        writer=csv.writer(f);writer.writerow('clip start n slot zone method sources projected covered base gain blind changed'.split())
        gain=0;projected=0;checks=0
        for (c,k,n),boxes in FOCUS.items():
            seq=load_seq(c,k,n);a=seq[0];b=seq[-1]
            h,w=a.shape[:2]
            base,grid=gpu(a,b,n,g)
            p=paths_for(a,b)
            x,y=p[:2];pr=proposals(p,grid)
            ox,oy,od=earlier(a,b,grid)
            common,i,j=np.intersect1d(oy*w+ox,y*w+x,return_indices=True)
            same={'old':od[i],'grid':pr['G'][j],'square':pr['P'][j],'chain':pr['C'][j]}
            u=x[j];v=y[j]
            ok=np.ones(len(i),bool)
            for d in same.values():
                xx,yy=u+d[:,0],v+d[:,1]
                ok&=(xx>=0)&(xx<w)&(yy>=0)&(yy<h)
            u=u[ok];v=v[ok]
            trs={key:transport(a,b,u,v,d[ok]) for key,d in same.items()}
            assert all(len(t[0])==len(u) for t in trs.values())
            trs['previousAll']=transport(a,b,ox,oy,od)
            print(c,k,'old',len(ox),'new',len(x),'common',len(u),flush=True)
            bank={m:transport(a,b,x,y,d) for m,d in pr.items()}
            for s,gt in enumerate(seq[1:-1],1):
                for name,tr in trs.items():
                    proj=project(tr,s/n,w)
                    for label,box in boxes.items():
                        r,_=score(proj,gt,base[s-1],box)
                        writer.writerow([c,k,n,s,label,name,len(tr[0]),*r])
                        if name=='previousAll':gain+=r[3];projected+=r[0]
                projections={m:project(tr,s/n,w) for m,tr in bank.items()}
                for label,box in boxes.items():
                    bs={m:score(t,gt,base[s-1],box)[1] for m,t in projections.items()}
                    for name,keys in GROUPS.items():
                        merged=[np.concatenate(t) for t in zip(*(projections[m] for m in keys))]
                        r,_=score(merged,gt,base[s-1],box)
                        block=np.maximum(0,np.maximum.reduce([bs[m] for m in keys])).sum()
                        stored=saved[label,s,name]
                        v0=[int(stored[m]) for m in ['covered','base','gain','blind','changed','block']]
                        assert v0==r[1:]+[block],(label,s,name,v0,r[1:],block)
                        checks+=1
        print('old',projected,gain,'cross-checked',checks)
        assert (projected,gain,checks)==(14284,33546943,108)
if __name__=='__main__':run()
