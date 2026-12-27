import sys,csv
from pathlib import Path
from statistics import median
from experiments.coarse_keep.summary import read
from experiments.coarse_keep.archive import save
from experiments.turn_accel.probe import cv,np

def summarise(card,group,data,ref,method):
    a,b=[[r for r in data if r['method']==m] for m in (ref,method)]
    assert a and len(a)==len(b)
    for x,y in zip(a,b):
        assert (x['group'],x['frame'],x['gap'])==(y['group'],y['frame'],y['gap'])
    def gain(k):
        av,bv=[sum(int(r[k]) for r in batch) for batch in [a,b]]
        return round(100*(1-bv/av),5) if av else ''
    delta=[(100*(int(y['sse'])/max(1,int(x['sse']))-1),y['frame'],y['gap']) for x,y in zip(a,b) if float(y['curve'])]
    worst,i,n=max(delta) if delta else (0,'','')
    return [card,group,ref,method,len(a),len(delta),*[gain(k) for k in ('sse','area','total','temporal')],
            sum(v[0]<0 for v in delta),sum(v[0]>0 for v in delta),sum(v[0]>10 for v in delta),round(worst,4),i,n,
            max((int(r['diff']) for r in b if not float(r['curve'])),default=0)]

def timings(card,rows):
    for n in ('2','4'):
        pairs=[]
        for frame in sorted({r['frame'] for r in rows}):
            def calc(m):
                vals=[float(r['flow'])+float(r['fusion']) for r in rows if r['frame']==frame and r['gap']==n and r['method']==m]
                assert len(vals)==14
                return median(vals)
            a,b,c=map(calc,['base','verify','full'])
            pairs.append([a,b,c,c-b,100*(c/b-1),c-a,100*(c/a-1)])
        assert len(pairs)==6
        yield [card,n,*[round(median(v),6) for v in zip(*pairs)]]

def collect(root,dest):
    dest.mkdir(exist_ok=True)
    summary,ms,doors,trigger=[],[],[],[]
    for card,part in [('1','local'),('0','final0')]:
        path=root/('card'+card)
        data=read(path/'wall.csv')
        assert len(data)==264*4
        old=read(root.parent/'frayxel-camera084'/part/'wall.csv')
        for m in ['base','verify']:
            expect={(int(r['start'])+int(r['slot']),r['n']):r['sse'] for r in old if r['method']==m}
            assert all(r['sse']==expect[int(r['frame']),r['gap']] for r in data if r['method']==m)
        data+=read(path/'other.csv')
        assert len(data)==340*4
        for group in dict.fromkeys(r['group'] for r in data):
            items=[r for r in data if r['group']==group]
            for ref,m in [('verify','full'),('verify','half'),('base','full')]:
                summary.append(summarise(card,group,items,ref,m))
            if group=='turn':
                for n in ('2','4'):
                    summary.append(summarise(card,group+n,[r for r in items if r['gap']==n],'verify','full'))
        for a,b,c,d in zip(*[iter(data)]*4):
            if float(c['curve']):
                trigger.append([card,c['group'],c['frame'],c['gap'],c['prev'],c['current'],round(.5+float(c['curve'])/4,5),
                                *[r['sse'] for r in (a,b,c,d)]])
        img=cv.imread(str(path/'door-354.png'),cv.IMREAD_GRAYSCALE)
        for label,im in zip(['real','base','verify','full'],np.hsplit(img,4)):
            x=im[82:160,120:267].mean(0)
            doors.append([card,label,815+x.argmin()])
        ms.extend(timings(card,read((path if card=='1' else root/'repeat')/'time.csv')))
    seq=read(root/'stream.csv')
    assert len(seq)==570
    for group in ['fresh','overlap','stream']:
        items=[r for r in seq if group=='stream' or r['group']==group]
        summary.append(summarise('1',group,items,'verify','full'))
    save(dest,'scores','card group ref method batches active mid_gain area_gain batch_gain temporal_gain better worse over10 worst_pct frame gap inactive_max_l1',summary)
    save(dest,'timing','card gap base verify full delta_verify_ms delta_verify_pct delta_base_ms delta_base_pct',ms)
    save(dest,'door','card method x',doors)
    save(dest,'trigger','card group frame gap prev current phase base verify full half',trigger)
    rows=read(root/'track.csv')
    save(dest,'track','case n matches q25 median q75 dx',[r.values() for r in rows])
if __name__=='__main__':collect(Path(sys.argv[1]),Path(sys.argv[2]))
