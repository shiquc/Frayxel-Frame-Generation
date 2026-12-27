from pathlib import Path
import csv,sys,numpy as np
from collections import Counter
D=Path(__file__).resolve().parent
def read(mode,filename):
    ans=[]
    for p in (D/mode).glob('*/'+filename+'.csv'):
        with p.open() as f:ans+=list(csv.DictReader(f))
    return ans
def pick(rows,**q):
    return [r for r in rows if all(r[k] in str(v).split() for k,v in q.items())]
def total(rows,k):return sum(int(r[k]) for r in rows)
def stats(rows):
    s=lambda k:total(rows,k)
    b=s('base')
    pct=lambda m:round(100*s(m)/b,5) if b else 0
    return [len(rows),s('pixels'),b,round(100*s('covered')/s('pixels'),3),pct('covered_sse'),
            *map(pct,['gain','block','blind','forced','unique_chain','unique_square']),
            s('fixes'),s('harms'),s('changed'),s('wins'),s('losses'),
            sum(int(r['blind'])>0 for r in rows),sum(int(r['blind'])<0 for r in rows)]
def main(mode):
    root=D/mode
    F,M,T=[read(mode,e) for e in ['scores','motion','times']]
    methods=list(dict.fromkeys(r['method'] for r in F))
    zones='head shoulder axe border rope'
    print('counts',len(T),len(F),len(M),methods)
    def table(name,cols):
        f=(root/(name+'.csv')).open('w',newline='');w=csv.writer(f);w.writerow(cols.split());return w,f
    writer,out=table('summary','card scope method frames pixels sse coverage covered_sse_pct oracle_pct block_pct blind_pct forced_pct chain_exclusive_pct square_exclusive_pct fixes harms changed better_pixels worse_pixels better_frames worse_frames')
    syn,sy=table('synthetic','card group method pixels supported hits hit_pct')
    for card in (1,0):
        sub=pick(F,card=card)
        if not sub:continue
        roi=pick(sub,zone=zones)
        real=pick(sub,zone='all',group='hd test')
        ctrl=pick(sub,zone='all',group='check')
        scopes={'roi':roi,**{name:pick(roi,zone=name) for name in zones.split()}}
        if card==1:
            scopes.update(real=real,hd=pick(real,group='hd'),test=pick(real,group='test'),hd4=pick(real,group='hd',n=4),hd2=pick(real,group='hd',n=2),real4=pick(real,n=4))
            for c in sorted(set(r['clip'] for r in real)):scopes['clip_'+c]=pick(real,clip=c)
            scopes['others']= [r for r in real if (r['clip'],r['start']) not in [('17','68'),('3','188'),('7','272')]]
        for g in ['thin','alpha','split','check']:scopes[g]=pick(sub,group=g,zone='all')
        for name in ['still','cut','pan','bar']:scopes[name]=pick(ctrl,clip=name)
        for scope,rows in scopes.items():
            for method in methods:
                r=pick(rows,method=method)
                if r:writer.writerow([card,scope,method,*stats(r)])
        for g in ['thin','alpha','split','thin alpha split']:
            for method in methods:
                r=pick(M,card=card,group=g,method=method)
                if not r:continue
                syn.writerow([card,g,method,*[total(r,k) for k in ('total','supported','exact2')],round(100*total(r,'exact2')/total(r,'total'),3)])
        if mode=='full':
            assert len(real)==(200 if card else 8)*9
            assert len(roi)==12*9
            assert len(ctrl)==12*9
            assert len(pick(M,card=card))==18*9
            assert len(pick(T,card=card))==(113 if card else 25)
            assert len({tuple(r.values())[:8] for r in sub})==len(sub)
            if card:assert total(pick(roi,method='grid'),'base')==1591217240
    out.close();sy.close()
    for n in (2,4):
        tm=pick(T,group='hd',card=1,n=n)
        if not tm:continue
        v=np.array([[float(r[m]) for m in ('search_ms','transport_ms','eval_ms','samples','anchors')] for r in tm])
        print(n,len(tm),'median search transport scoring samples anchors',np.median(v,axis=0),'search + transport median,p95',np.percentile(v[:,:2].sum(1),[50,95]))
    fm=pick(F,group='test hd',card=1,zone='all',method='chain')
    if fm:
        a=sorted((int(r['blind']),r['clip'],r['start'],r['n'],r['slot']) for r in fm)
        print('blind extremes',a[:3],a[-3:])
    print('verified')
if __name__=='__main__':main(sys.argv[1])
