from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from signals import *
from contextlib import ExitStack
import importlib.util
spec=importlib.util.spec_from_file_location("prior",BANK/'test.py')
prior=importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
def sets(part,shards,short,card):
    folder=HERE.parent/'frayxel-tiny-choice-075'
    records=[r for r in read(folder/'manifest-1.csv') if r['split']!='train']
    records.sort(key=lambda r:(r['clip'],int(r['start']),int(r['n'])) not in FOCUS)
    for r in records[part::shards]:
        c,k,n=r['clip'],int(r['start']),int(r['n'])
        if (short or card==0) and (c,k,n) not in FOCUS:continue
        with np.load(folder/'1'/f'{c}_{k}_{n}.npz') as z:
            seq=z['frames']
            assert sum(round(cv.norm(a,b,cv.NORM_L2SQR)) for a,b in zip(seq[1:-1],z['base']))==int(r['sse'])
        yield r['split'],c,k,seq,None
    if not short:
        extra=[*synthetic(),*prior.split_edges()]
        yield from extra[part::shards]
def tsum(r):
    h,w=r.shape
    a=cv.copyMakeBorder(r.astype('f'),0,(-h)%8,0,(-w)%8,cv.BORDER_CONSTANT,value=0)
    return (cv.resize(a,(a.shape[1]//8,a.shape[0]//8),interpolation=cv.INTER_AREA)*64).ravel().astype('d')
def order(x,area):
    # Midrank percentile by pixel area, exact uniform split across a tied boundary.
    vals,inv=np.unique(x,return_inverse=True)
    count=np.bincount(inv,weights=area)
    before=np.cumsum(count)-count
    return (before[inv]+.5*count[inv])/area.sum()
def select(x,area):
    ix=np.argsort(x)[::-1]
    mass=np.cumsum(area[ix])
    size=mass[-1]*.2
    cut=x[ix[np.searchsorted(mass,size)]]
    ties=(x==cut)
    hi=(x>cut)
    return hi+(ties*((size-area[hi].sum())/area[ties].sum()))
def ranking(data,risk,cut=False):
    h,w=risk.shape
    area=tsum(np.ones_like(risk));signals={}
    for name,m in zip(('geo','photo','change','back'),(*cv.split(data),risk)):
        signals[name]=tsum(m)/area if not cut else np.zeros_like(area)
    signals['joint']=(order(signals['photo'],area)+order(signals['back'],area))*.5
    maps={m:select(v,area) for m,v in signals.items()}
    assert all(abs(q@area-.2*w*h)<.01 for q in maps.values())
    return area,maps,signals
def assess_risk(log,key,b,g,area,maps,boxes,mask):
    bad=maximum(b,g)>32
    edges,band=contours(g);pred,covered=contours(b)
    delta=cv.subtract(b,g,dtype=cv.CV_32F)
    sse=sum(cv.multiply(z,z) for z in cv.split(delta))
    counts=np.stack([tsum(v) for v in (bad,pred>band,edges>covered,sse)])
    # Exact SSE totals in the candidate scoring table. Block sums are below 2^24.
    totals=counts.sum(1)
    for m,map0 in maps.items():
        log['rank'].writerow([*key,'all',m,bad.size,round(.2*bad.size,4),*totals.astype('i8'),*(counts@map0).round(4)])
        if not boxes and mask is None:continue
        full=np.repeat(np.repeat(map0.reshape((bad.shape[0]+7)//8,-1),8,0),8,1)[:bad.shape[0],:bad.shape[1]]
        zone={label:np.s_[y:y+h,x:x+w] for label,(x,y,w,h) in boxes.items()}
        if mask is not None:zone['strip']=mask
        for label,r in zone.items():
            sub=full[r]
            e=np.stack([x[r].ravel() for x in (bad,pred>band,edges>covered,sse)]).astype('d')
            log['rank'].writerow([*key,label,m,sub.size,round(sub.sum(),4),*e.sum(1).astype('i8'),*(e@sub.ravel()).round(4)])
    return int(totals[3]),int(totals[0]),int(totals[1]),int(totals[2])
def verdict(base,cand,acc,score):
    h,w=base.shape[:2]
    idx=np.flatnonzero(maximum(base,cand))
    delta=cand.reshape(-1,3)[idx].astype('f')-base.reshape(-1,3)[idx]
    gain,support=exact(acc,idx,delta)
    comb=gain.sum(0)
    supported=(support>=.25).all(0)
    both=supported&(gain>0).all(0)
    bid=(idx//w//8)*((w+7)//8)+(idx%w//8)
    gate={'all':np.ones(len(idx),bool),'sum':comb>0,'both':both}
    for key in ('photo','back','joint'):
        # Keep only high-risk tiles. Ties crossing the budget are excluded, never decided with truth.
        gate[key]=score[key][bid]>=1-1e-8
    gate['bothJoint']=both&gate['joint']
    return idx,gate
def score_gate(log,key,which,idx,gate,base,candidate,truth,boxes,totals,ref,previous,last):
    h,w=base.shape[:2]
    before=base.reshape(-1,3)[idx].astype('i')-truth.reshape(-1,3)[idx]
    after=candidate.reshape(-1,3)[idx].astype('i')-truth.reshape(-1,3)[idx]
    gain=(before*before-after*after).sum(1,dtype='i')
    hi=abs(before).max(1);lo=abs(after).max(1)
    fix=(hi>32)&(lo<=16);harm=(lo>32)&(hi<=16)
    bad=(hi>32).astype('i')-(lo>32)
    x=idx%w;y=idx//w
    roi={'all':np.ones(len(idx),bool)}
    basezone={'all':totals[0]}
    for name,(i,j,r,s) in boxes.items():
        roi[name]=(x>=i)&(x<i+r)&(y>=j)&(y<j+s)
        sl=np.s_[j:j+s,i:i+r]
        basezone[name]=round(cv.norm(base[sl],truth[sl],cv.NORM_L2SQR))
    for zone,active in roi.items():
        for m,flag in gate.items():
            use=active&flag
            good=np.maximum(0,gain[use]).sum()
            net=gain[use].sum()
            result=[basezone[zone],int(use.sum()),net,good,good-net,fix[use].sum(),harm[use].sum(),bad[use].sum()]
            if m=='all':
                refrow=ref[(*key,zone,which)]
                assert (basezone[zone],use.sum(),net,fix[use].sum(),harm[use].sum())==refrow,(key,which,zone,result,refrow)
            log['gates'].writerow([*key,zone,which,m,*result])
    if which=='chain':
        for m in ('base','both','bothJoint'):
            pred=base
            if m!='base':
                pred=base.copy()
                keep=idx[gate[m]]
                pred.reshape(-1,3)[keep]=candidate.reshape(-1,3)[keep]
            err=cv.subtract(pred,truth,dtype=cv.CV_16S)
            l1=round(cv.norm(err,cv.NORM_L1))
            temporal=round(cv.norm(err,previous[m],cv.NORM_L1)) if m in previous else l1
            if last:temporal+=l1
            previous[m]=err
            if m=='base':sse,bad0,extra,miss=totals
            else:
                extra,miss,_=contour_counts(pred,contours(truth))
                sse=round(cv.norm(err,cv.NORM_L2SQR));bad0=totals[1]-bad[gate[m]].sum()
                assert sse==totals[0]-gain[gate[m]].sum()
            log['quality'].writerow([*key,m,sse,l1,bad0,extra,miss,temporal])
def process(log,g,q,rec,card,ref):
    group,c,k,seq,mask=rec;n=len(seq)-1
    a,b=seq[0],seq[-1];h,w=a.shape[:2]
    base,grid,data=renders(g,q,a,b,n)
    cut=grid.max()>=16000
    if not cut:assert np.max(abs(data[...,2].astype('i')-maximum(a,b)))<=1
    flow=cv.resize(grid,None,fx=4,fy=4)
    boxes=FOCUS.get((c,k,n),{})
    tr=transport_bank(a,b,grid)
    previous={}
    for j,mid in enumerate(base,1):
        key=group,c,k,n,card,j
        start=time.perf_counter()
        acc,risk=reconstruction(a,b,mid,flow,j/n)
        elapsed=time.perf_counter()-start
        area,maps,signals=ranking(data[j-1],risk,cut)
        log['times'].writerow([*key,round(elapsed*1000,3),int((acc[:,:,0].sum(0)==0).sum()),h*w,int(cut)])
        truth=seq[j]
        totals=assess_risk(log,key,mid,truth,area,maps,boxes,None if mask is None else mask[j])
        for which,candidate,best in options(mid,tr,j/n):
            idx,gate=verdict(mid,candidate,acc,maps)
            score_gate(log,key,which,idx,gate,mid,candidate,truth,boxes,totals,ref,previous,j==n-1)
        del acc
def main():
    name,part,count,card=sys.argv[1:5];part=int(part);count=int(count);card=int(card)
    dst=HERE/name/f'{card}-{part}'
    dst.mkdir(parents=True)
    ref={}
    for folder in (BANK/'full').glob(f'{card}-*'):
        for r in read(folder/'scores.csv'):
            ref[r['group'],r['clip'],int(r['start']),int(r['n']),card,int(r['slot']),r['zone'],r['method']]=tuple(int(r[v]) for v in ('base','changed','blind','fixes','harms'))
    with ExitStack() as s:
        log={}
        for k,cols in [('rank','zone method pixels selected bad extra missing sse hit_bad hit_extra hit_missing hit_sse'),('gates','zone bank method base changed gain positive negative fixes harms bad_saved'),('quality','method sse l1 bad extra missing temporal'),('times','ms unsupported pixels cut')]:
            f=s.enter_context((dst/(k+'.csv')).open('x',newline='',buffering=1))
            log[k]=csv.writer(f);log[k].writerow(('group clip start n card slot '+cols).split())
        g=s.enter_context(device(card));q=s.enter_context(probe(card))
        sanity({'base':g,'confidence':q})
        print(g.adapter,flush=True)
        for it,rec in enumerate(sets(part,count,name=='smoke',card)):
            t=time.perf_counter();process(log,g,q,rec,card,ref)
            print(it,*rec[:3],len(rec[3])-1,round(time.perf_counter()-t,2),flush=True)
        print('finished',it+1,flush=True)
if __name__=='__main__':main()
