import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
from collections import defaultdict
def group(v,key):
    d=defaultdict(list)
    for r in v:d[tuple(r[k] for k in key.split())].append(r)
    return d
def tot(v,k):return sum(int(r[k]) for r in v)
def save(n,v):
    with (D/(n+'.csv')).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,list(v[0]));w.writeheader();w.writerows(v)
def rel(r):return 100*int(r['dsse'])/max(1,int(r['sse']))
def quality(v):
    x=lambda k:tot(v,k)
    values=[rel(r) for r in v]
    return dict(frames=len(v),equal=sum(int(r['changed'])==0 for r in v),better=sum(p<0 for p in values),worse=sum(p>0 for p in values),sse=round(100*x('dsse')/max(1,x('sse')),7),l1=round(100*x('dl1')/max(1,x('l1')),7),best=round(min(values),6),worst=round(max(values),6),**{k:x(k) for k in 'pixels changed d8 d32 fix harm dbad betterN worseN dedge dtemporal'.replace('betterN worseN','').split()},pixelBetter=x('better'),pixelWorse=x('worse'),peakDamage=max(int(r['mostWorse']) for r in v))
def summarize(v,k):
    return [dict(zip(k.split(),key),**quality(g)) for key,g in sorted(group(v,k).items())]
def result():
    v=read(D/'frames.csv');p=read(D/'plan.csv')
    primary=[r for r in v if r['group']=='main']
    print('inputs',len(p),'frames',len(v),'clips',len(group(primary,'clip')),'games',len({r['game'].lower() for r in primary}))
    print('per group:')
    for r in summarize(v,'group card'):print(*r.values())
    save('summary',summarize(v,'group card'))
    save('rates',summarize(v,'group card rate'))
    save('clips',summarize(v,'group card clip'))
    save('games',summarize(primary,'card game'))
    print('primary rates')
    for r in summarize(primary,'card rate'):print(*r.values())
    print('worst and best for main')
    extremes=[]
    for c in '10':
        a=sorted([r for r in primary if r['card']==c],key=rel)
        for r in a[:3]+a[-3:]:
            print(c,*[r[k] for k in 'idx clip start rate slot changed d8 d32 harm'.split()],round(rel(r),6));extremes.append(dict(r,rel=rel(r)))
        print('changed clips',[(r['clip'],r['changed']) for r in summarize(a,'clip') if r['changed']])
    save('extremes',extremes)
    zones=read(D/'zones.csv')
    print('zones changed',[(r['card'],r['idx'],r['zone'],r['changed']) for r in zones if int(r['changed'])][:30])
    print('zones',len(zones))
    crops={r['name']:r for r in read(D/'crops.csv')}
    for tag,r in crops.items():print(tag,r['idx'],r['slot'],r['delta'],*[p[int(r['idx'])][k] for k in ('clip','start','rate')])
    if 'final' in sys.argv:
        assert len(p)==27+18+176+86*9
        assert len(v)==sum((int(a['rate'])-1)*2 for a in p)==len(group(v,'idx card slot'))
        assert len(primary)==2*86*31 and len(group(primary,'clip'))==43
        assert all(len(g)==2 for g in group(v,'idx slot').values())
        assert len(zones)==3954 and {r['card'] for r in zones}=={'0','1'}
        save('zone_summary',[dict(card=k[0],zone=k[1],rows=len(g),changed=tot(g,'changed'),base=tot(g,'base_l1'),delta=tot(g,'valid_l1')-tot(g,'base_l1')) for k,g in sorted(group(zones,'card zone').items())])
        hold=[r for r in primary if int(r['rate']) in (4,6) and (int(r['idx'])-221)%9>=5]
        save('extra',summarize(hold,'card rate'))
def v2():
    v=read(D/'v2.csv')
    print('v2',len(v))
    game=[r for r in v if r['ref_sse'] and r['clip']!='still']
    out=[]
    for key,rows in group(game,'card api profile').items():
        s=tot(rows,'ref_sse')
        rels=[100*(int(r['valid_sse'])/max(1,int(r['ref_sse']))-1) for r in rows]
        out.append(dict(zip('card api profile'.split(),key),count=len(rows),sse=round(100*(tot(rows,'valid_sse')/s-1),6),better=sum(x<0 for x in rels),worse=sum(x>0 for x in rels),worst=round(max(rels),5),changed=tot(rows,'changes'),peak=max(int(r['maxchange']) for r in rows)))
    if out:save('v2summary',out)
    for r in out: print(*r.values())
    if 'final' in sys.argv:
        assert len(out)==18 and all(x['count']==32 for x in out)
        ramp=[r for r in v if r['clip']=='ramp']
        assert len(ramp)==270 and max(int(r['valid_gap']) for r in ramp)<=1
        print('RAMP:',[(k,max(int(r['original_gap']) for r in rs),max(int(r['valid_gap']) for r in rs)) for k,rs in group(ramp,'rate').items()])
def timing():
    rows=read(D/'times.csv')
    def stats(key,g):
        ans=dict(zip(key.split(),(g[0][k] for k in key.split())))
        for col in ['total','fusion','flow']:
            for q in [50,95]:
                a,b=[np.percentile([float(r[col]) for r in g if r['version']==m],q) for m in ['base','valid']]
                pre=col+str(q)
                ans.update({pre+'a':round(a,6),pre+'b':round(b,6),pre+'pct':round(100*(b/a-1),4)})
        return ans
    def summarize_time(k):
        return [stats(k,g) for _,g in sorted(group(rows,k).items())]
    t=summarize_time('card height n case')
    rounds=summarize_time('card height n run case')
    save('scene_times',t);save('round_times',rounds)
    out=[]
    for key,items in group(t,'card height n').items():
        a=dict(zip('card height n'.split(),key))
        runs=[r for r in rounds if (r['card'],r['height'],r['n'])==key]
        for col in ('total50','total95','fusion50','fusion95','flow50'):
            for end in ['a','b','pct']:
                a[col+end]=round(float(np.median([r[col+end] for r in items])),5)
        for run in '01':
            a['run'+run]=round(float(np.median([r['total50pct'] for r in runs if r['run']==run])),4)
        out.append(a)
        print(*a.values())
    save('speed',out)
    if 'final' in sys.argv:
        assert len(rows)==2880 and len(t)==30 and len(rounds)==60
        assert all(len(g)==48 for g in group(rows,'case n card version').values())
        assert all(len(g)==2 for g in group(rows,'case n card run round').values())
if __name__=='__main__':
    result()
    if (D/'v2.csv').is_file():v2()
    if (D/'times.csv').is_file():timing()
