"""Summarize per-window errors and verify the previously recorded base."""
from experiments.grid_shift.report import groups,load,total
from experiments.coarse_keep.archive import save
from pathlib import Path
import numpy as np
import sys

FIELDS='sse l1 edge temporal extra missing bad diff8 diff32 edge8'.split()

def compare(data):
    baseline={(r['clip'],r['center']):r for r in data if r['method']=='base'}
    for (m,),rows in groups(data,'method'):
        if m=='base':continue
        assert len(baseline)==len(rows)
        ref=[baseline[r['clip'],r['center']] for r in rows]
        change=[round(100*(total(rows,k)/total(ref,k)-1),5) for k in FIELDS]
        err=[100*(int(r['sse'])/int(b['sse'])-1) for r,b in zip(rows,ref)]
        def wins(*fields):
            return sum(all(int(a[k])<int(b[k]) for k in fields) for a,b in zip(rows,ref))
        worst=rows[np.argmax(err)]
        yield [m,len(rows),*change,total(rows,'fix'),total(rows,'harm'),wins('sse'),wins('edge','temporal','missing'),
               round(min(err),5),round(max(err),5),worst['clip'],worst['center']]

def check_grid(p):
    cache={}
    for r in load(p.parent/'frayxel-scenes084','pairs'):
        key=r['clip'],r['center'],r['n'],r['card']
        cache[key]=cache.get(key,0)+int(r['base'])
    shifts={}
    for r in load(p.parent/'frayxel-grid084','main'):
        if r['dx']!='1':continue
        key=r['clip'],r['center'],r['n'],r['card']
        shifts.setdefault(key,[]).append(r)
    for name in ('grid1','grid0'):
        for r in load(p/name,'quality'):
            if r['method']!='base':continue
            key=r['clip'],r['center'],r['n'],r['card']
            assert cache[key]==int(r['sse'])
            for k in ('diff8','diff32','edge8'):
                assert int(r[k])==total(shifts[key],k)

def summary(p,dst):
    dst.mkdir(exist_ok=True)
    totals=[]
    detail=[]
    cols='method windows '+' '.join(FIELDS)+' fix harm sse_wins joint_wins best worst worst_clip worst_frame'
    for name,count in [('screen',180),('grid1',344),('grid0',258),('hd1',144),('hd0',144)]:
        rows=load(p/name,'quality')
        assert len(rows)==count,(name,len(rows))
        if name.startswith('grid'):
            for key,g in groups(rows,'card n group'):
                for row in compare(g):totals.append([name,*key,*row])
            unused=[r for r in rows if r['group']=='motion' and r['center'] not in distinct[r['clip']]]
            for key,g in groups(unused,'card n'):
                for row in compare(g):totals.append([name,*key,'held',*row])
        if name=='screen':
            distinct={c:{r['center'] for r in g} for (c,),g in groups(rows,'clip')}
            screen={(r['clip'],r['center'],r['n'],r['method']):r for r in rows}
        if name=='grid1':
            for r in rows:
                k=r['clip'],r['center'],r['n'],r['method']
                if k in screen:assert screen[k]==r
        for key,g in groups(rows,'card n'):
            for row in compare(g):totals.append([name,*key,'all',*row])
        if name!='screen':
            for key,g in groups(rows,'card n clip'):
                for row in compare(g):detail.append([name,*key,*row])
    check_grid(p)
    save(dst,'summary','test card n group '+cols,totals)
    save(dst,'clips','test card n clip '+cols,detail)

def timing(p,dst):
    results=[]
    for card in (1,0):
        rows=load(p,'time-'+str(card))
        for key,g in groups(rows,'n case'):
            times={}
            for (m,),v in groups(g,'method'):
                assert len(v)==24
                times[m]=np.percentile([float(r['flow'])+float(r['compose']) for r in v],[50,95])
            for m,t in times.items():
                results.append([card,*key,m,*np.round(t,5),*np.round(100*(t/times['base']-1),4)])
    save(dst,'timing','card n clip method p50 p95 median_delta p95_delta',results)

def adjacent(p,dst):
    rows=load(p,'adjacent')
    assert len(rows)==120
    old=load(p.parent/'frayxel-grid084','extra')
    ref={(r['clip'],r['center'],r['first']):r for r in old if r['x']=='1' and r['first']!='0'}
    for r in rows:
        a=ref[r['clip'],r['center'],r['first']]
        assert a['diff8']==r['base8'] and a['cutA']==r['cut']
    output=[]
    for key,g in groups([r for r in rows if r['cut']=='0'],'group'):
        output.append([*key,len(g),total(g,'pixels'),*[round(100*total(g,k)/total(g,'pixels'),5)
                       for k in ['base8','test8','changed8']]])
    save(dst,'adjacent','group pairs pixels base_pct test_pct change_pct',output)

if __name__=='__main__':
    p,dst=map(Path,sys.argv[1:3])
    summary(p,dst)
    timing(p,dst)
    adjacent(p,dst)
