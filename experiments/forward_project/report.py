"""Aggregate independent groups. Keep previous raw runs and check their identical reference rows."""
import sys
from pathlib import Path
import numpy as np
from experiments.edge_interp.report import compare, FIELDS, timing, groups, load, save, total

def quality(work,out):
    summary,detail=[],[]
    fields='method windows '+' '.join(FIELDS)+' fix harm sse_wins joint_wins best worst worst_clip worst_frame changed'
    control=load(work,'control')
    assert len(control)==180 and total(control,'outputs')==300 and not total(control,'mismatch')
    for test in ['grid1','grid0','hd1','hd0']:
        rows=load(work/test,'quality')
        if test=='grid1':
            extra=load(work/'cross1','quality')
            assert [r for r in rows if r['method']=='base']==[r for r in extra if r['method']=='base']
            rows.extend(r for r in extra if r['method']!='base')
        base=[r for r in rows if r['method']=='base']
        ref=load(work.parent/'frayxel-center084'/test,'quality')
        assert base==[r for r in ref if r['method']=='base']
        assert len(rows)==len(base)*(5 if test=='grid1' else 4)
        for key,batch in groups(rows,'card n'):
            def record(data,kind,name):
                for metrics in compare(data):
                    changed=total([r for r in data if r['method']==metrics[0]],'changes')
                    kind.append([test,*key,name,*metrics,changed])
            record(batch,summary,'all')
            if test.startswith('grid'):
                for (group,),q in groups(batch,'group'):record(q,summary,group)
            else:
                record([r for r in batch if r['clip']!='7'],summary,'without7')
            for (clip,),q in groups(batch,'clip'):record(q,detail,clip)
    save(out,'summary','test card n group '+fields,summary)
    save(out,'clips','test card n clip '+fields,detail)

def synthetic(work,out):
    a,b=load(work,'known'),load(work,'known2')
    assert len(a)==96 and len(b)==48
    assert [r for r in a if r['method']=='base']==[r for r in b if r['method']=='base']
    result=[]
    for k,rows in groups(a+[r for r in b if r['method']!='base'],'clip inject'):
        ref=[r for r in rows if r['method']=='base']
        for (name,),q in groups(rows,'method'):
            result.append([*k,name,total(q,'endpoints'),total(q,'hit'),total(q,'changed'),
                           *[round(100*(total(q,f)/total(ref,f)-1),6) for f in ['object','outside','sse']]])
    save(out,'known','clip inject method endpoints hit changed object_pct outside_pct sse_pct',result)

def speed(work,out):
    timing(work,out)
    result=[]
    for card in [1,0]:
        for (n,),q in groups(load(work,'time-'+str(card)),'n'):
            med={}
            for (m,),g in groups(q,'method'):
                med[m]=np.array([np.median([float(r['flow'])+float(r['compose']) for r in v])
                                 for k,v in groups(g,'case')])
                assert len(med[m])==4
            for name,x in med.items():
                base=med['base']
                result.append([card,n,name,*np.round([np.median(x),np.median(x-base),100*np.median(x/base-1)],5)])
    save(out,'speed','card n method median_ms delta_ms delta_pct',result)

if __name__=='__main__':
    work,out=map(Path,sys.argv[1:])
    out.mkdir(exist_ok=True)
    speed(work,out)
    synthetic(work,out)
    quality(work,out)
