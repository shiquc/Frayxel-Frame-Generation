"""Train a shared scalar matching cost. The shader evaluates candidates independently."""
from pathlib import Path
import torch as t,numpy as np,json,sys,math
from torch import nn
t.set_num_threads(4)
t.manual_seed(821);rng=np.random.default_rng(81)
dev='mps' if t.backends.mps.is_available() else 'cpu'
run=sys.argv[1];round2='--hard' in sys.argv
out=Path(run);out.mkdir(exist_ok=True)
def load(s,worst=False):
    feats=[]; errs=[]; groups=[]
    for path in sorted((Path('features')/s).glob('s*')):
        src=Path('synth')/s/path.name
        j=json.loads((src/'scene.json').read_text())
        h,w=j['height']//4,j['width']//4
        label=np.fromfile(src/'truth.f16','e').reshape(2,h,w,4)[:,1::4,1::4,:].transpose(1,0,2,3).reshape(-1,4).astype('f')
        X=np.fromfile(path/'vectors.rgba16f','e').reshape(-1,9,24)
        if np.max(X[:,0,0])>10000:continue
        assert len(label)==len(X)
        err=np.linalg.norm(X[:,:,:2].astype('f')-label[:,None,:2],axis=2)
        sel=(err.ptp(1)>.16) if hasattr(err,'ptp') else (np.ptp(err,axis=1)>.16)
        sel&=(label[:,2]>0)|(rng.random(len(X))<.24)
        if worst:sel&=(err[:,0]>.9)|(label[:,3]>0)|(rng.random(len(X))<.2)
        idx=np.where(sel)[0]
        if len(idx)>1050:idx=rng.choice(idx,1050,False)
        feats.append(X[idx,:,4:])
        errs.append(err[idx]);groups.append(label[idx,2:])
    print(s,len(feats),sum(map(len,feats)),flush=True)
    return [t.from_numpy(np.concatenate(a)).to(dev).float() for a in [feats,errs,groups]]
V=load('valid');T=load('train')
if round2:T=[t.cat([a,b]) for a,b in zip(T,load('hard',True))]
if '--cinema' in sys.argv:
    T=[t.cat([a,b]) for a,b in zip(T,load('cinema'))]
extended='--layers' in sys.argv
if extended:
    T=[t.cat([a,b]) for a,b in zip(T,load('layers'))]
    U=load('reserve')
width=24 if extended else 12
model=nn.Sequential(nn.Linear(20,width),nn.ReLU(),nn.Linear(width,1)).to(dev)
optim=t.optim.AdamW(model.parameters(),lr=.012,weight_decay=.0002)
steps=6700 if extended else 4300 if "--cinema" in sys.argv else 3200 if round2 else 1800
sched=t.optim.lr_scheduler.CosineAnnealingLR(optim,steps,.0007)
best=1e8;history=[]
def evaluate(X,E,G):
    logits=model(X).squeeze(2)
    perf=E.gather(1,logits.argmax(1,keepdim=True)).squeeze(1)
    v,b=G[:,0],G[:,1]
    def avg(x,w):return (x*w).sum()/w.sum().clamp(min=1)
    return [float(x) for x in (avg(E[:,0],v),avg(perf,v),avg(E[:,0],v*b),avg(perf,v*b),avg(perf,1-v),avg(E.min(1).values,v))]
for step in range(steps+1):
    if step%100==0:
        with t.no_grad():
            m=evaluate(*V)
            print(step,*[round(x,4) for x in m],flush=True)
            val=m[1]+.68*m[3]+.20*m[4]
            metric=[step]+m
            if extended:
                u=evaluate(*U)
                metric+=u
                print('reserve',step,*[round(x,4) for x in u],flush=True)
                val+=1.3*(u[1]+.68*u[3]+.20*u[4])
            history.append(metric)
            if val<best:
                best=val
                params={k:v.detach().cpu().tolist() for k,v in model.state_dict().items()}
                (out/'weights.json').write_text(json.dumps(dict(params=params,step=step,valid=m,metrics=metric,width=width),indent=2))
        (out/'curve.json').write_text(json.dumps(history))
    if step==steps:break
    ids=t.randint(0,len(T[0]),(4096,),device=dev)
    x,e,g=[z.index_select(0,ids) for z in T]
    v,b=g.unbind(1)
    logits=model(x).squeeze(2)
    gap=e-e.min(1,keepdim=True).values
    cost=(gap+.02).log1p()*2.4 + gap.clamp(max=32)*.12
    target=(-cost).softmax(1)
    weight=(.6+.4*v)*(1+.65*b)
    loss=-(weight*(target*logits.log_softmax(1)).sum(1)).mean()
    if round2:
        # Expected robust vector error and subpixel accuracy. Do not steer
        # through the invisible destination when only the foreground is known.
        scale=1+e.min(1).values.clamp(max=12)
        penalty=(gap.clamp(max=60)*.17+(gap/scale[:,None]).log1p()*1.8)
        edge=(.65+v*.35)*(1+1.15*b)
        loss=.5*loss+.5*((logits.softmax(1)*penalty).sum(1)*edge).mean()
    if extended:
        # Group related candidates and penalize the probability of a gross
        # directional error, with an emphasis on boundaries and occlusions.
        toler=1.25+.05*e.min(1).values
        bad=(gap/(toler[:,None]+gap))
        edge=(.84+.16*v)*(1+.75*b)
        loss=.82*loss+.65*((logits.softmax(1)*bad).sum(1)*edge).mean()
    optim.zero_grad(set_to_none=True);loss.backward();optim.step();sched.step()
