import numpy as np,csv
from pathlib import Path
D=Path(__file__).resolve().parent/'final'
def read(n):
    with (D/(n+'.csv')).open() as f:return list(csv.DictReader(f))
F,Z,P=map(read,('frames','zones','pairs'))
assert len(F)==2480 and len(P)==214 and len(set(tuple(r.values())[:7] for r in F))==2480
def sub(data,**k):return [r for r in data if all(r[a] in str(b).split() for a,b in k.items())]
def s(data,k):return sum(int(r[k]) for r in data)
def change(v,b):return round((v-b)*100/b,5) if b else v-b
def pct(data,b,keys):return [change(s(data,k),s(b,k)) for k in keys.split()]
def summary(data,tag):
    b=sub(data,method='base')
    for m in 'direct plain matte seam'.split():
        r=sub(data,method=m)
        print(tag,m,*pct(r,b,'sse l1 bad extra missing temporal'),s(r,'changed'),s(r,'fix'),s(r,'harm'),sum(int(t['sse'])<int(u['sse']) for t,u in zip(r,b)),sum(int(t['sse'])>int(u['sse']) for t,u in zip(r,b)),len(b))
for card in ['1','0']:
    print('Card',card,'method dSSE% dL1% dbad% dextra% dmissing% dtemporal% changed fix harm better worse total')
    for t in ['hd test','hd','test','thin','alpha','check']:
        summary(sub(F,group=t,card=card),t)
    for n in ['2','4']:
        summary(sub(F,group='hd test',n=n,card=card),'real'+n)
    for n in ['2','4']:
        q=sub(P,group='hd',card=card,n=n)
        times=np.array([[float(r[k]) for k in ['prep_ms','cut_ms','apply_ms']] for r in q])
        print(n,'HD CPU',len(q),'med p95',np.percentile(times.sum(1),[50,95]).round(2),'med stages',np.median(times,axis=0).round(2))
    q=sub(P,group='hd test',card=card)
    print('sites ray usable cut cut_ray',*[s(q,k) for k in 'sites ray usable cut cut_ray'.split()])
    print('ROI SSE delta % base -> direct plain matte seam, seam changed')
    for t in ['thin','alpha','hd']:
        for roi in sorted(set(r['roi'] for r in sub(Z,group=t))):
            q=sub(Z,group=t,roi=roi,card=card)
            print(t,roi,*[pct(sub(q,method=m),sub(q,method='base'),'sse')[0] for m in 'direct plain matte seam'.split()],s(sub(q,method='seam'),'changed'))
    for clip in sorted(set(r['clip'] for r in sub(F,group='hd test'))):
        q=sub(F,group='hd test',card=card,clip=clip)
        b=sub(q,method='base');r=sub(q,method='seam')
        print(clip,*pct(r,b,'sse l1 bad extra missing temporal'),s(r,'fix'),s(r,'harm'),s(r,'changed'))
    q=sub(F,group='hd test',card=card)
    b=sub(q,method='base');r=sub(q,method='seam')
    print('total px',s(b,'pixels'))
    values=sorted((int(y['sse'])-int(x['sse']),y['clip'],y['start'],y['n'],y['slot']) for x,y in zip(b,r))
    print(values[:3],values[-3:])
print('crops')
for r in {r['name']:r for r in read('crops')}.values():print(*r.values())
if (D/'isolate.csv').exists():
    I=read('isolate')
    for tag in ['seam','matte']:
        for t in ['hd test','hd','test','thin','alpha']:
            rows=sub(I,method=tag,group=t)
            total=0
            for a in ['solid','ray','erase','vsplain']:
                q=sub(rows,area=a)
                print(tag,t,a,*[s(q,k) for k in 'pixels sse l1 fix harm'.split()])
                if a!='vsplain':total+=s(q,'sse')
            f=sub(F,group=t,card=1)
            assert total==s(sub(f,method=tag),'sse')-s(sub(f,method='base'),'sse')
            if tag=='matte':assert s(q,'sse')==s(sub(f,method=tag),'sse')-s(sub(f,method='plain'),'sse')
    print('isolation checked')
