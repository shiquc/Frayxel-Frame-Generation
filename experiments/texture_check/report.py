"""Sum paired errors before division. Keep runs within a window and multiplier."""
import csv,sys
from collections import defaultdict
from itertools import groupby
from pathlib import Path

METRICS='sse l1 edge temporal bad moving'.split()
def read(p):
    with p.open(encoding='utf-8') as f:return list(csv.DictReader(f))
def save(path,rows):
    with path.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def group(rows,keys):
    g=defaultdict(list)
    for r in rows:g[tuple(r[k] for k in keys.split())].append(r)
    return g
def game(name):
    return {'marvelspiderman':'Marvelspiderman'}.get(name,name.split('/')[0])
def delta(x,y):
    return round(100*(y-x)/x,6) if x else (0 if y==0 else None)
def calc(rows):
    names={}
    for m in METRICS:
        names[m]=delta(sum(r[m][0] for r in rows),sum(r[m][1] for r in rows))
    return names
def merge(work,method='half4',source=None):
    ids={r['clip']:game(r['game']) for r in read(work/'windows.csv')}
    data=read((source or work)/'frames.csv')
    rows=[]
    for x,y in zip([r for r in data if r['method']=='base'],[r for r in data if r['method']==method]):
        tags='clip window start n slot card'.split()
        assert x['method']=='base' and all(x[k]==y[k] for k in tags)
        a={k:x[k] for k in tags}
        a.update(game=ids[x['clip']],method=y['method'])
        a.update({m:(int(x[m]),int(y[m])) for m in METRICS})
        rows.append(a)
    return rows
def score(rows):
    series=[]
    sustained=[]
    for key,seq in group(rows,'clip window n').items():
        series.append([sum(r['sse'][1]-r['sse'][0] for r in batch)
                       for batch in group(seq,'start').values()])
        sustained.append([calc(batch)['sse']>1 for batch in group(seq,'start').values()])
    allb=[x for seq in series for x in seq]
    df=[delta(*r['sse']) for r in rows]
    assert None not in df
    return dict(frames=len(rows),win=sum(x<0 for x in allb),loss=sum(x>0 for x in allb),
                tie=allb.count(0),**calc(rows),better1=sum(x<-1 for x in df),
                worse1=sum(x>1 for x in df),best=min(df),worst=max(df),
                streak1=max((len(list(g)) for seq in sustained for loss,g in groupby(seq) if loss),default=0),
                streak=max((len(list(g)) for seq in series for loss,g in groupby(seq,lambda x:x>0) if loss),default=0))
def report(work,dest):
    rows=merge(work)
    dest.mkdir(exist_ok=True,parents=True)
    for file,cols in [('windows','card game clip window n'),('clips','card game clip'),
                      ('games','card game'),('rates','card n'),('overall','card')]:
        out=[dict(**dict(zip(cols.split(),k)),**score(v)) for k,v in sorted(group(rows,cols).items())]
        save(dest/(file+'.csv'),out)
        if file=='overall':print(out)
        if file=='games':
            for card in '10':
                g=[r for r in out if r['card']==card]
                print(card,len(g),sum(r['sse']<0 for r in g),sum(r['sse']==0 for r in g),
                    [(r['game'],r['sse'],r['loss'],r['streak']) for r in g if r['sse']>0])
if __name__=='__main__':report(*map(Path,sys.argv[1:]))
