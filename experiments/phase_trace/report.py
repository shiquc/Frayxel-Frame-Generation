"""Compare the original and extended search at matched geometry progress."""
from experiments.phase_trace.tracks import *

DEST=DIR/'results'
def point_stats(folder,k):
    records=load(folder,'points_'+'_'.join(k[:3]))
    u=[r for r in records if int(r['slot'])==int(k[3])]
    result=[]
    for b,rows in groups(u,'method side'):
        p,q,x,s=np.array([[float(r[n]) for n in 'ax ay bx by x y sx sy'.split()] for r in rows]).reshape(-1,4,2).transpose(1,0,2)
        v=q-p
        t=((x-p)*v).sum(1)/(v*v).sum(1)
        diff=length(s-(p if b[1]=='a' else q))
        result.append([*k,*b,len(t),*np.percentile(t,[25,50,75]).round(5),
                       round(np.median(length(x-p-int(k[3])*.25*v)),3),round(np.median(diff),3)])
    if not result:return [],None
    assert len(result)==4 and len({r[8] for r in result})==1
    return result,max(1,min(19,round(20*result[0][8])))

def report(work,cards):
    DEST.mkdir(exist_ok=True)
    pts=[]
    tests=[]
    phases=[]
    roi=[]
    stats=[]
    for card in cards:
        folder=work/f'checked{card}'
        before=history(card)
        checks=load(folder,'check')
        grid=load(folder,'scan')
        steps=load(folder,'stage')
        assert len(checks)==132 and len(grid)==132*21 and len(steps)==132*6
        assert max(int(r['max_difference']) for r in checks)<=1
        stats.append([card,total(checks,'different_bytes'),max(int(r['max_difference']) for r in checks)])
        for k,g in groups(grid,'clip center group slot'):
            p,t=point_stats(work/'checked1',k)
            if card==1:pts.extend(p)
            d={(r['method'],int(r['tick'])):int(r['sse']) for r in g}
            i=int(k[3])*5
            assert len(d)==42 and all(d['base',j]==d['agree',j] for j in [0,20])
            assert (d['base',i],d['agree',i])==before[(*k[:3],int(k[3]))]
            matches=[r for r in steps if (r['clip'],r['center'],r['group'],r['slot'])==k]
            st={(r['method'],r['kind']):int(r['sse']) for r in matches}
            assert len(st)==12 and all(st[m,'final']==d[m,i] for m in ['base','agree'])
            phase=lambda m:min(range(21),key=lambda j:d[m,j])
            delta=lambda j:change(d['agree',j],d['base',j])
            phases.append([card,*k,i*5,p[0][6] if p else 0,5*t if t else '',phase('base')*5,phase('agree')*5,
                           delta(i),delta(t) if t else '',change(d['agree',t],d['agree',i]) if t else '',
                           change(d['base',t],d['base',i]) if t else '',change(d['agree',phase('agree')],d['agree',i])])
            tests.append([card,*k,*[change(st['agree',n],st['base',n]) for n in ['a','b','raw_warp','repaired','biased','final']]])
            if k[:3]==FOCUS:
                roi.extend([[card,r['method'],k[3],r['kind'],r['sse'],r['crop']] for r in matches])
    save(DEST,'phase','card clip center group slot nominal points tracked best_base best_agree delta tracked_delta retime_agree retime_base oracle_agree',phases)
    save(DEST,'points','clip center group slot method side count q25 progress q75 linear_error sampled_error',pts)
    save(DEST,'stages','card clip center group slot a b raw_warp repaired biased final',tests)
    save(DEST,'focus','card method slot stage sse crop',roi)
    save(DEST,'checks','card different_bytes max_difference',stats)
    split=[]
    for k,g in groups(load(work,'split'),'clip center group method slot phase'):
        assert len(g)==4
        d={r['mode']:int(r['sse']) for r in g}
        assert abs(d['nominal']-history(1)[(*k[:3],int(k[4]))][int(k[3]=='agree')])<100
        split.append([*k,*[change(d[m],d['nominal']) for m in ('geometry','mix','both')]])
    save(DEST,'split','clip center group method slot phase geometry mix both',split)
    for card in cards:
        for loss in (True,False):
            d=[x for x in phases if x[0]==card and (x[10]>0)==loss]
            print(card,loss,len(d),'delta negative',sum(r[11]<0 for r in d if r[11]!=''),
                  'retime improved',sum(r[12]<0 for r in d if r[12]!=''))
            if loss:
                for r in d:print(*r)

if __name__=='__main__':report(Path(sys.argv[1]),[int(c) for c in sys.argv[2:]] or [1,0])
