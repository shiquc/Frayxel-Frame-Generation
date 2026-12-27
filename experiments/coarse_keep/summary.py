from pathlib import Path
from statistics import median
import sys,csv

def read(p):
    with p.open() as f:return list(csv.DictReader(f))

def quality(p):
    rows=read(p)
    for group in dict.fromkeys(r['group'] for r in rows):
        for n in ('2','4'):
            data=[r for r in rows if r['group']==group and r['n']==n]
            base=[r for r in data if r['method']=='base']
            for m in dict.fromkeys(r['method'] for r in data if r['method']!='base'):
                items=[r for r in data if r['method']==m]
                if len(items)!=len(base):continue
                def s(q,k):return sum(int(v[k]) for v in q)
                def gain(k):return round(100*(1-s(items,k)/s(base,k)),5) if s(base,k) else 0
                errors=[100*(int(r['sse'])-int(b['sse']))/max(1,int(b['sse'])) for r,b in zip(items,base)]
                worst=items[errors.index(max(errors))]
                yield [group,n,m,len(items),*[gain(k) for k in ('sse','l1','area','bad','weak')],sum(x<0 for x in errors),sum(x>0 for x in errors),sum(x>1 for x in errors),round(max(errors),4),worst['clip'],worst['start'],worst['slot'],s(items,'changed')]

def timing(p):
    data=read(p)
    for m in dict.fromkeys(r['method'] for r in data if r['method']!='base'):
        for n in ('2','4'):
            values=[]
            for c in dict.fromkeys(r['case'] for r in data):
                def metric(method):
                    g=[float(r['flow'])+float(r['fusion']) for r in data if r['method']==method and r['case']==c and r['n']==n]
                    assert len(g)==24
                    return median(g)
                a,b=metric('base'),metric(m)
                values.append([b-a,100*(b/a-1)])
            assert len(values)==6
            yield [m,n,*[round(median(x),5) for x in zip(*values)]]

if __name__=='__main__':
    for root in sys.argv[1:]:
        print(root)
        for name in ('wall','game','pan','bench'):
            p=Path(root)/(name+'.csv')
            if p.exists():
                for r in (timing(p) if name=='bench' else quality(p)):print(*r)
