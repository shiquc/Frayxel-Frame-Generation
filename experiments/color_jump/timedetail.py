import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from report import *
def stats(g):
    row=dict(count=len(g)//2)
    for col,q in [('total',50),('total',95),('fusion',50),('fusion',95),('flow',50)]:
        a,b=[np.percentile([float(r[col]) for r in g if r['version']==m],q) for m in ('base','valid')]
        row.update({col+str(q)+k:round(v,6) for k,v in zip(['a','b','pct'],[a,b,(b/a-1)*100])})
    return row
v=read(D/'times.csv')+read(D/'repeat.csv')
t=read(D/'tail.csv')
assert len(v)==6720 and len(t)==1200
assert all(len(g)==2 for g in group(t,'run round').values())
out=[dict(run=k[0],**stats(g)) for k,g in group(t,'run').items()]+[dict(run='all',**stats(t))]
save('tail_stat',out)
v+=t
scenes=[dict(card=k[0],height=k[1],n=k[2],case=k[3],**stats(g)) for k,g in sorted(group(v,'card height n case').items())]
save('pooled_scenes',scenes)
med=[dict(card=k[0],height=k[1],n=k[2],**{f:round(float(np.median([r[f] for r in g])),5) for f in list(g[0])[4:]}) for k,g in group(scenes,'card height n').items()]
save('pooled',med)
assert len(med)==16 and len(scenes)==40
