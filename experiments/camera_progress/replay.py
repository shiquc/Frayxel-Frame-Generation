"""Score one externally supplied progress interval per archived target with no new GPU runs.
CSV field lo_pct and hi_pct are percentages on [0,100]. Missing values mean 'use nominal'.
These scans change time globally. They do not emulate a selective geometry-only shader.
"""
from pathlib import Path
import sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tracks import *
def key(r):return (r['clip'],r['center'],r['group'],int(r['slot']))
def choose(rows):
    assert len(rows)==66 and len(set(key(r) for r in rows))==66
    result={}
    for r in rows:
        k=key(r);normal=k[-1]*5
        if not str(r['lo_pct']).strip() and not str(r['hi_pct']).strip():
            result[k]=normal;continue
        x,y=float(r['lo_pct'])/5,float(r['hi_pct'])/5
        if not 0<=x<=y<=20:raise ValueError('Invalid progress boundaries '+str(k))
        # Represent only interior ticks inside the supplied interval. No extrapolation between stored samples.
        low=max(1,math.ceil(x));high=min(19,math.floor(y))
        result[k]=min(high,max(low,normal)) if low<=high else normal
    for a in set(k[:3] for k in result):
        ks=[(*a,j) for j in (1,2,3)]
        u,v,w=[result[k] for k in ks]
        if not u<v<w:
            for k in ks:result[k]=5*k[-1]
    return result
def score(rows):
    ticks=choose(rows)
    archive=read(D/'timing_replay.csv')
    result=[]
    for card in ('1','0'):
        scan=read(D.parent/f'frayxel-phase084/checked{card}/scan.csv')
        s={(*key(r),int(r['tick'])):int(r['sse']) for r in scan if r['method']=='base'}
        for r in archive:
            if r['card']!=card:continue
            k=key(r);t=ticks[k];base=int(r['baseN'])
            assert base==s[(*k,k[-1]*5)]
            val=s[(*k,t)]
            result.append(dict(card=card,clip=k[0],center=k[1],group=k[2],slot=k[3],nominal=k[-1]*25,selected=t*5,
                               base=base,value=val,delta=round(100*(val/base-1),6)))
    return result
def report(rows):
    for card in '10':
        v=[z for z in rows if z['card']==card]
        for name in ['all']+['omit_'+s for s in sorted(set(r['clip'] for r in v))]:
            g=[r for r in v if 'omit_'+r['clip']!=name]
            print(card,name,len(g),'SSE%',round(100*(sum(z['value'] for z in g)/sum(z['base'] for z in g)-1),6),
                  'win/loss',sum(z['value']<z['base'] for z in g),sum(z['value']>z['base'] for z in g),'max%',max(z['delta'] for z in g))
def main():
    if len(sys.argv)==1:
        tmp=[dict(clip=r['clip'],center=r['center'],group=r['group'],slot=r['slot'],lo_pct='',hi_pct='') for r in read(D/'timing_replay.csv') if r['card']=='1']
        assert all(r['base']==r['value'] for r in score(tmp))
        save('signals_template',tmp)
        original=[r for r in read(D/'tick_uncertainty.csv') if r['method']=='base']
        track={key(r):int(r['tracked'])*5 for r in original}
        demo=[dict(r,lo_pct=track[key(r)]-5,hi_pct=track[key(r)]+5) for r in tmp]
        y=score(demo)
        assert len(y)==len(original)==132 and all(key(m)==key(n) and int(n['guarded'])==m['value'] and m['card']==n['card'] for m,n in zip(y,original))
        save('reference_only',y)
    else:
        if len(sys.argv)!=2:raise ValueError('Give one interval CSV')
        y=score(read(Path(sys.argv[1])))
    report(y)
if __name__=='__main__':main()
