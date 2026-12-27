import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from report import *
from difflib import unified_diff
assert (D/'valid/Release/midpoint.hlsl').read_text(encoding='utf-8')==shader('valid')
(D/'change.diff').write_text(''.join(unified_diff(shader('base').splitlines(True),shader('valid').splitlines(True),'a/frayxel/midpoint.hlsl','b/frayxel/midpoint.hlsl')),encoding='utf8')
rows=[r for r in read(D/'frames.csv') if r['group']=='main']
for c in '10':
    v=[r for r in rows if r['card']==c]
    print('card',c)
    for skip in ([],['5'],['5','20'],['5','20','12']):
        g=[r for r in v if r['clip'] not in skip]
        print('exclude',skip,len(g),tot(g,'dsse'),100*tot(g,'dsse')/tot(g,'sse'),tot(g,'changed'),tot(g,'harm'),tot(g,'fix'),tot(g,'dtemporal'))
    ranked=sorted([(tot(g,'changed'),k[0],tot(g,'dsse'),tot(g,'harm'),tot(g,'fix')) for k,g in group(v,'game').items()], reverse=True)
    print('active',sum(x[0]>0 for x in ranked),ranked[:10])
    print('harm',[(r['idx'],r['game'],r['rate'],r['slot'],r['harm']) for r in v if int(r['harm'])])
print('odd changes',sum(int(r['changes']) for r in read(D/'v2.csv') if r['clip']=='odd'))
def times(file,rounds):
    rows=read(D/(file+'.csv'))
    assert len(rows)==5*2*2*rounds*48 if file=='repeat' else len(rows)==2880
    assert all(len(g)==2 and {r['version'] for r in g}=={'base','valid'} for g in group(rows,'case n card run round').values())
    results=[]
    for (c,h,n),g in sorted(group(rows,'card height n').items()):
        def pct(q,col,v):
            a,b=[np.percentile([float(r[col]) for r in v if r['version']==m],q) for m in ('base','valid')]
            return np.array([a,b,(b/a-1)*100])
        def agg(q,col,g):
            return np.median([pct(q,col,z) for z in group(g,'case').values()],axis=0)
        row=dict(test=file,card=c,height=h,n=n)
        for col,q in [('total',50),('total',95),('fusion',50),('flow',50)]:
            for k,x in zip(('a','b','pct'),agg(q,col,g)):row[col+str(q)+k]=round(x,5)
        runs=[agg(50,'total',[r for r in g if int(r['run'])==i])[2] for i in range(rounds)]
        row.update(runMin=round(min(runs),5),runMax=round(max(runs),5))
        results.append(row)
    return results
if 'final' in sys.argv:
    results=times('times',2)+times('repeat',4)
    save('all_times',results)
    for r in results:
        if r['test']=='repeat':print(*r.values())
