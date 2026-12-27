"""Aggregate checks without rerendering. Keep source-window and controlled stress results separate."""
from pathlib import Path
import sys
import numpy as np
from experiments.grid_shift.report import groups,load,total,save

def change(a,b):
    return round(100*(a-b)/b,6) if b else ''

def key(r):
    return tuple(r[k] for k in ('clip','center','n','group'))

def paired(rows,fields):
    base={key(r):r for r in rows if r['method']=='base'}
    for (name,),g in groups(rows,'method'):
        if name=='base':continue
        assert len(g)==len(base)
        ref=[base[key(r)] for r in g]
        diff=[int(r['sse'])-int(b['sse']) for r,b in zip(g,ref)]
        delta=[change(int(r['sse']),int(b['sse'])) or 0 for r,b in zip(g,ref)]
        worst=g[np.argmax(delta)]
        best=g[np.argmin(delta)]
        omit=int(np.argmin(diff))
        yield [name,len(g),sum(d<0 for d in diff),sum(d==0 for d in diff),sum(d>0 for d in diff),
               *[change(total(g,k),total(ref,k)) for k in fields],
               min(delta),best['clip'],best['center'],max(delta),worst['clip'],worst['center'],
               change(total(g,'sse')-int(g[omit]['sse']),total(ref,'sse')-int(ref[omit]['sse']))],g

def report(work,dst):
    dst.mkdir(exist_ok=True)
    screen=[]
    tail='best best_clip best_center worst worst_clip worst_center without_top'
    cache={}
    for job in ('scan','range','lite'):
        rows=load(work/job,'scan')
        assert len(rows)==90*{'scan':7,'range':5,'lite':2}[job]
        for r in rows:
            k=(*key(r),r['method'])
            if k in cache:assert cache[k]==r
            cache[k]=r
        for (group,),q in groups(rows,'group'):
            for fields,g in paired(q,['sse','bad']):
                screen.append([job,group,*fields,*[total(g,k) for k in ('changed5','points','miss5','miss0','severe','recover','damage')]])
    save(dst,'scan','job group method batches win tie loss sse bad '+tail+' cells endpoints miss5 miss0 severe recover damage',screen)
    save(dst,'track','clip center n group method points miss5 miss0 severe recover damage changed5 sse sse0',
         [[r[k] for k in 'clip center n group method points miss5 miss0 severe recover damage changed5 sse sse0'.split()]
          for r in cache.values() if r['method'] in ('base','slope','lean') and r['group']=='motion'])
    rows=load(work,'verify')
    if (work/'rest-1.csv').exists():
        for card in (1,0):
            rows+=load(work,'rest-'+str(card))
    extra=load(work/'guard','guard')
    assert len(extra)==718
    rows+=extra
    assert len({(*key(r),r['card'],r['method']) for r in rows})==len(rows)
    expected={'motion':60,'control':30,'fast':74,'quiet':51,'pattern':94,'shift':50}
    summary=[]
    changes=[]
    for (card,group),g in groups(rows,'card group'):
        assert len(g)==expected[group]*5,(card,group,len(g))
        if group in ('motion','control') and card=='1':
            for r in g:
                if r['method']=='guard':continue
                b=cache[(*key(r),r['method'])]
                assert r['sse']==b['sse'] and r['cells']==b['changed5']
        for n,q in [('all',g)]+[(a[0],v) for a,v in groups(g,'n') if group in ('motion','control')]:
            for fields,batch in paired(q,['sse','l1','edge','temporal','bad']):
                summary.append([card,group,n,*fields,total(batch,'fix'),total(batch,'harm'),total(batch,'cut')])
        if group=='fast':
            for fields,batch in paired([r for r in g if r['clip']!='1'],['sse','l1','edge','temporal','bad']):
                summary.append([card,'fast_no1','4',*fields,total(batch,'fix'),total(batch,'harm'),total(batch,'cut')])
        for (clip,center,n),batch in groups(g,'clip center n'):
            ref=next(r for r in batch if r['method']=='base')
            for r in batch:
                if int(r['cells'])>0:
                    changes.append([card,group,clip,center,n,r['method'],r['cells'],
                                    change(int(r['sse']),int(ref['sse'])),r['fix'],r['harm']])
    assert len(rows)==sum(expected.values())*10
    save(dst,'quality','card group n method batches win tie loss sse l1 edge temporal bad '+tail+' fix harm cut',summary)
    save(dst,'changes','card group clip center n method cells sse fix harm',changes)
    speed(work,dst)
    speed(work/'guard',dst,'guard_')

def speed(work,dst,prefix=''):
    records=[]
    result=[]
    for card in (1,0):
        rows=load(work,'time-'+str(card))
        for (n,),q in groups(rows,'n'):
            for label in ('normal','turn'):
                selected=[r for r in q if r['case'].startswith('turn')==(label=='turn')]
                stats={}
                for (m,),items in groups(selected,'method'):
                    totals=[]
                    for (clip,),v in groups(items,'case'):
                        assert len(v)==24
                        values=[float(r['flow'])+float(r['compose']) for r in v]
                        median,tail=np.percentile(values,[50,95])
                        records.append([card,n,clip,m,round(median,6),round(tail,6)])
                        totals.append(median)
                    stats[m]=np.array(totals)
                for name,a in stats.items():
                    ref=stats['base']
                    result.append([card,n,label,name,*np.round([np.median(a),np.median(a-ref),100*np.median(a/ref-1)],5)])
    save(dst,prefix+'timing','card n clip method p50 p95',records)
    save(dst,prefix+'speed','card n group method ms delta_ms pct',result)

if __name__=='__main__':report(Path(sys.argv[1]),Path(sys.argv[2]))
