from pathlib import Path
import sys, csv
from collections import defaultdict,Counter
import statistics as st
D=Path(__file__).resolve().parent
def load(name):
    with (D/name).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def group(rows,keys):
    out=defaultdict(list)
    for row in rows:out[tuple(row[k] for k in keys.split())].append(row)
    return out
def val(rows,col):return [float(r[col]) for r in rows]
def total(rows,col):return sum(int(r[col]) for r in rows)
def pct(x,y):return 100*(y/x-1)
def save(name,rows):
    with (D/name).open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def p95(v):return st.quantiles(v,n=100,method='inclusive')[94]
def timing(ver):
    t=load(ver+'_time.csv')
    assert len(t)==2*23*2*20*2
    def cells(groupkeys):
        data=[]
        for key,q in group(t,groupkeys).items():
            r=dict(zip(groupkeys.split(),key))
            x,y=([v for v in q if v['method']==m] for m in ('base',ver))
            assert len(x)==len(y) and len(x) in (20,40)
            assert len({v['crc'] for v in x})==len({v['crc'] for v in y})==1
            r.update(match=int(x[0]['crc']==y[0]['crc']),samples=len(x))
            for kind in ('total','fusion','flow'):
                for tag,fun in [('50',st.median),('95',p95)]:
                    a,b=[fun(val(g,kind)) for g in [x,y]]
                    r.update({kind+tag+'_a':a,kind+tag+'_b':b,kind+tag+'_delta':pct(a,b)})
            data.append(r)
        return data
    cols='card group scene width height n'
    scenes=cells(cols);runs=cells(cols+' run')
    save(ver+'_scenes.csv',scenes);save(ver+'_rounds.csv',runs)
    data=[]
    for key,q in group(scenes,'card group n').items():
        if key[1] not in ('main','mixed'):continue
        r=dict(zip(('card','group','n'),key))
        for name in ('total50','total95','fusion50','fusion95','flow50'):
            for suffix in ('_a','_b','_delta'):
                r[name+suffix]=st.median(val(q,name+suffix))
            r[name+'_slower']=sum(i>0 for i in val(q,name+'_delta'))
        data.append(r)
        print(*key,'P50 medians A,B / median of deltas / P95 delta / fusion delta', *[round(r[col],3) for col in ('total50_a','total50_b','total50_delta','total95_delta','fusion50_delta')])
    save(ver+'_summary.csv',data)
    for r in scenes:
        if r['n']=='6' and r['group']!='mixed':
            print(r['card'],r['scene'],*[round(r[col],3) for col in ('total50_a','total50_b','total50_delta','total95_delta','fusion50_delta')])
def quality(ver):
    prefix='' if ver=='reuse' else ver+'_'
    r=load(prefix+'frames.csv')
    game=[x for x in r if x['group']=='game']
    assert len(game)==2408
    print('clips games',len(group(game,'clip')),len({v['game'].casefold() for v in game}))
    for key,q in group(game,'card n').items():
        ch=[a for a in q if int(a['changed'])]
        print(*key,len(q),total(q,'pixels'),'changed frames, pixels, max',len(ch),total(ch,'changed'),max(val(q,'max')))
        if ch:
            print('SSE delta',total(ch,'gt_sse_after')-total(ch,'gt_sse_before'),Counter((int(z['gt_sse_after'])>int(z['gt_sse_before']))-(int(z['gt_sse_after'])<int(z['gt_sse_before'])) for z in ch))
    c=load(prefix+'coverage.csv')
    for key,q in group([x for x in c if x['group']=='game' and x['n']=='6'],'card').items():
        print('coverage',*key)
        for col,den in [('old','pixels'),('added','pixels'),('added_groups','groups')]:
            print(col,'weighted,median',*[round(i,4) for i in (100*total(q,col)/total(q,den),st.median(100*int(v[col])/int(v[den]) for v in q))])
        for z in q:
            if (z['clip'],z['start']) in (('21','142'),('21','434'),('command-and-conquer','116')):
                print(z['clip'],z['start'],round(int(z['added'])/int(z['pixels'])*100,3),round(int(z['added_groups'])/int(z['groups'])*100,3))
    print('synthetic/test',len(r)-len(game),'changed pixels',total(r,'changed')-total(game,'changed'))
def apis(ver):
    v=load(ver+'_v2.csv')
    print('v2',len(v),total(v,'changed'),max(val(v,'max')))
    for key,q in group(v,'card api profile').items():
        ch=[a for a in q if int(a['changed'])]
        if ch:print(*key,len(ch),total(q,'changed'),max(val(q,'max')))
    if ver=='guard':
        b=load('reuse_v2.csv')
        assert len(v)==len(b)==2454
        assert all([r[k] for k in ('card','api','profile','scene','n','slot','baseCRC')]==[s[k] for k in ('card','api','profile','scene','n','slot','baseCRC')] for r,s in zip(v,b))
if __name__=='__main__':
    for arg in sys.argv[2:]:globals()[arg](sys.argv[1])
