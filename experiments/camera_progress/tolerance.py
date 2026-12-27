"""Finite uncertainty in archived tick data, never run a new candidate."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tracks import *
def rel(a,b):return round((a/b-1)*100,5)
def main():
    v=read(D/'timing_replay.csv')
    out=[]
    for card in ('1','0'):
        rows=read(D.parent/f'frayxel-phase084/checked{card}/scan.csv')
        scan={(r['clip'],r['center'],r['group'],r['slot'],r['method'],int(r['tick'])):int(r['sse']) for r in rows}
        for r in v:
            if card!=r['card']:continue
            for m in ('base','agree'):
                k=r['clip'],r['center'],r['group'],r['slot'],m
                nominal=int(r['nominal'])//5;t=int(r['tracked'])//5
                q=[scan[(*k,i)] for i in range(21)]
                baseline=q[nominal]
                assert baseline==int(r[m+'N']) and q[t]==int(r[m+'T'])
                lo,hi=sorted([nominal,t])
                projected=max(t-1,min(t+1,nominal))
                out.append(dict(card=card,method=m,clip=k[0],center=k[1],group=k[2],slot=k[3],nominal=nominal,tracked=t,active=int(t!=nominal),
                        projected=projected,guarded=q[projected],
                        base=baseline,central=q[t],low=q[t-1],high=q[t+1],worst=max(q[t-1:t+2]),best=min(q[t-1:t+2]),
                        safe=int(max(q[t-1:t+2])<=baseline),strict=int(max(q[t-1:t+2])<baseline),
                        pathSafe=int(max(q[lo:hi+1])<=baseline),gain=q[t]-baseline))
    save('tick_uncertainty',out)
    summary=[]
    for c in ('1','0'):
        for m in ('base','agree'):
            for scope in ('all','active','quiet','noPubg'):
                g=[r for r in out if r['card']==c and r['method']==m and (scope=='all' or scope=='noPubg' and not r['clip'].startswith('p') or scope=='active' and r['active'] or scope=='quiet' and not r['active'])]
                val=lambda k:sum(x[k] for x in g)
                summary.append(dict(card=c,method=m,scope=scope,frames=len(g),central=rel(val('central'),val('base')),
                         guarded=rel(val('guarded'),val('base')),wins=sum(x['guarded']<x['base'] for x in g),losses=sum(x['guarded']>x['base'] for x in g),maxRise=max(rel(x['guarded'],x['base']) for x in g),
                         early=rel(val('low'),val('base')),late=rel(val('high'),val('base')),
                         equalDirectionMean=rel((val('low')+val('high'))/2,val('base')),
                         worst=rel(val('worst'),val('base')),safe=val('safe'),strict=val('strict'),pathSafe=val('pathSafe')))
    save('tolerance',summary)
if __name__=='__main__':main()
