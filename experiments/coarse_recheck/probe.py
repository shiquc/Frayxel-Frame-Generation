"""Swap only the first six-level flow pass of the standard SDR D3D11 path."""
from pathlib import Path
from contextlib import contextmanager,ExitStack
from unittest.mock import patch
import os,sys,ctypes as ct
import numpy as np
from experiments.coarse_adapt import run as parent
from experiments.coarse_adapt.run import edit,TMP,table,cv,flow_grid,pair,peak
from experiments.edge_interp.probe import D3D11
from experiments.coarse_adapt.report import load,save,groups,total,change
from experiments.coarse_adapt import blind,periodic,cases,verify
from experiments.pan_luma.real import scores,edge

HERE=Path(__file__).parent
OLD=TMP/'frayxel-adapt084'
PICKS=parent.HERE/'results/holdout'

def shader(m):
    s=parent.shader('guard')
    if m=='guard':return s
    if m=='agree':
        s=shader('both')
        s=edit(s,'groupshared uint signs;', 'groupshared uint signs;\ngroupshared uint survivors;')
        s=edit(s,'signs = 0;', 'signs = 0; survivors = 0;')
        s=edit(s,'    if (!valid) return;\n    [branch] if (any(offer!=0))','    float4 fallback=trial;\n    [branch] if (any(offer!=0))')
        mark='    nextVectors[id] = cut ? CUT_MOTION.xxxx : trial;'
        return edit(s,mark,'''    uint count=uint(any(fallback.xy!=trial.xy))+uint(any(fallback.zw!=trial.zw));
    if (count>0) InterlockedAdd(survivors,count);
    GroupMemoryBarrierWithGroupSync();
    if (!valid) return;
    if (survivors<4) trial=fallback;
'''+mark)
    assert m in ('flash','detail','both')
    mark='groupshared uint directionVotes;'
    s=edit(s,mark,(HERE/'check.hlsl').read_text(encoding='utf-8-sig')+'\n'+mark)
    if m in ('flash','both'):
        s=edit(s,'if (lane == 0) directionVotes = 0;','if (lane == 0) { directionVotes = 0; signs = 0; }')
        s=edit(s,'trial = pairedCoarse(p, local);','addSigns(p);\n        trial = pairedCoarse(p, local);')
        s=edit(s,'3*flatCount<active)', '3*flatCount<active && 5*max(signs&255u,signs>>8)<8*active)')
        s='#define FLASH 1\n'+s
    if m in ('detail','both'):
        s=edit(s,'[branch] if (any(offer!=0)) trial=acceptOffers(trial,offer);','''[branch] if (any(offer!=0)) {
        float4 candidate=acceptOffers(trial,offer);
        float2 p=min(id*4.0+1.5,float2(size)-1);
        trial.xy=validateMove(p,trial.xy,candidate.xy,false);
        trial.zw=validateMove(p,trial.zw,candidate.zw,true);
    }''')
        s='#define CHECK 1\n'+s
    return s

@contextmanager
def methods(work,card,names):
    with ExitStack() as stack:
        dev={}
        for m in names:
            with patch.dict(os.environ,FRAYXEL_DLL=str(work/'probe.dll')):
                g=stack.enter_context(D3D11(card,shader=work/'probe.hlsl'))
            assert g.embedded_shaders
            if m!='base':
                f=work/(m+'.hlsl')
                src=shader(m)
                if f.exists():assert f.read_text(encoding='utf8')==src
                else:f.write_text(src,encoding='utf8')
                swap=g.lib.fxTestPass
                swap.argtypes=[ct.c_void_p,ct.c_wchar_p,ct.c_int]
                if swap(g.handle,str(f),113 if m in ('detail','both','agree') else 13):
                    raise RuntimeError(g.lib.fxLastError())
            dev[m]=g
            print(card,m,flush=True)
        yield dev

def key(r):
    return r['clip'],r['center'],r['group'],r['n']

def samples():
    for motif,period,dx,dy,s in periodic.scenes():
        yield motif+str(period),f'{dx}_{dy}',motif,s
    for c,i,group,k,buf in blind.frames(PICKS):
        for n in [2,4]:yield c,str(i),group,buf[2-n//2:3+n//2]
    for c,i,group,s in cases.cases():yield c,str(i),group,s

def previous(card):
    prior=load(OLD/'blind','quality')+load(OLD/'blind','periodic')+load(OLD,'verify')+load(OLD/'guard','guard')
    if (OLD/'rest-1.csv').exists():prior+=load(OLD,'rest-'+str(card))
    data={(key(r),r['method']):r for r in prior if r['card']==str(card) and r['method'] in ('base','guard')}
    assert len(data)==815*2,len(data)
    return data

def evaluate(work,card,tag,dev,screen):
    prior=previous(card)
    dst=work/tag
    dst.mkdir()
    seen=set()
    with (dst/'quality.csv').open('x',newline='',buffering=1) as f,(dst/'phases.csv').open('x',newline='',buffering=1) as h:
        log=table(f,'clip center group n card method cells sse l1 edge temporal bad fix harm')
        slots=table(h,'clip center group n card method slot sse0 sse')
        for j,(c,i,group,s) in enumerate(samples()):
            n=len(s)-1
            k=(c,i,group,str(n))
            if j%50==0:print(tag,j,c,i,flush=True)
            assert k not in seen
            seen.add(k)
            if screen and not int(prior[k,'guard']['cells']):continue
            a,b=s[0],s[-1]
            level=5 if min(a.shape[:2])>=625 else 4
            for m,g in dev.items():
                u=pair(g,a,b,n)
                grid=flow_grid(g,a.shape,level).reshape(-1,2)
                if m=='base':
                    orig=grid
                    ref=u
                    baseline=[int(prior[k,'base'][t]) for t in ['sse','l1','edge','temporal','bad']]+[0,0]
                    assert sum(round(cv.norm(r,x,cv.NORM_L2SQR)) for r,x in zip(s[1:-1],u))==baseline[0]
                if m=='guard':offers=grid
                changed=(orig!=grid).any(1)
                cells=int(changed.sum())
                if m!='base':
                    assert np.array_equal(grid[changed],offers[changed]),(k,m,'outside proposals')
                if not cells:
                    assert np.array_equal(ref,u)
                    result=baseline
                else:
                    err0=[peak(r,x) for r,x in zip(s[1:-1],ref)]
                    err=[peak(r,x) for r,x in zip(s[1:-1],u)]
                    fix=sum(int(((x>32)&(y<=16)).sum()) for x,y in zip(err0,err))
                    harm=sum(int(((y>32)&(x<=16)).sum()) for x,y in zip(err0,err))
                    result=scores(s,u,[edge(r) for r in s[1:-1]])+[sum(int((y>32).sum()) for y in err),fix,harm]
                if m=='guard':
                    assert cells==int(prior[k,m]['cells']) and result[0]==int(prior[k,m]['sse']),(k,m,result)
                if m=='both':
                    for slot,(r,x,y) in enumerate(zip(s[1:-1],ref,u),1):
                        if cells:slots.writerow([*k,card,m,slot,round(cv.norm(r,x,cv.NORM_L2SQR)),round(cv.norm(r,y,cv.NORM_L2SQR))])
                    if card==1 and int(prior[k,'guard']['cells']) and group in ('old','new','motion','fast','fence'):
                        verify.draw(dst,(m,group,c,i,n,'win' if result[0]<baseline[0] else 'loss'),s,ref,u)
                log.writerow([*k,card,m,cells,*result])
    assert len(seen)==815

if __name__=='__main__':
    work,card,tag=Path(sys.argv[1]),int(sys.argv[2]),sys.argv[3]
    screen=tag.startswith('screen')
    names=['base','guard','flash','detail','both'] if screen else ['base','guard','both']
    with methods(work,card,names) as dev:
        evaluate(work,card,tag,dev,screen)
