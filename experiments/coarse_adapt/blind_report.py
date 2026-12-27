"""Verify per-slot results and export compact holdout tables."""
from experiments.coarse_adapt.blind import *
from experiments.coarse_adapt.report import key,change
from shutil import copyfile

def summarize(work):
    out=work/'blind'
    export=DEST/'holdout'
    export.mkdir(exist_ok=True)
    for file in ['sources.csv','picks.csv','freeze.json','phases.csv']:
        copyfile(out/file,export/file)
    real=load(out,'quality')
    syn=load(out,'periodic')
    phases=load(out,'phases')
    assert len(real)==1440 and len(syn)==384
    assert len({(*key(r),r['card'],r['method']) for r in real+syn})==1824
    base={(r['card'],*key(r)):r for r in real+syn if r['method']=='base'}
    summary=[]
    detail=[]
    for card in ['1','0']:
        for data,label in [(real,'real'),(syn,'periodic')]:
            selected=[r for r in data if r['card']==card]
            subsets=[('all',selected),*[(g[0],v) for g,v in groups(selected,'group')]]
            if label=='real':
                subsets.extend([('n'+g[0],v) for g,v in groups(selected,'n')])
                subsets.extend([('tag_'+g[0],v) for g,v in groups(selected,'tag')])
                subsets.append(('no_cut',[r for r in selected if r['cut']=='0']))
            for tag,subset in subsets:
                for result,rows in paired(subset,['sse','l1','edge','temporal','bad']):
                    summary.append([card,label,tag,*result,total(rows,'fix'),total(rows,'harm'),total(rows,'cut')])
            for r in selected:
                if not int(r['cells']):continue
                b=base[card,*key(r)]
                if label=='real':
                    found=[t for t in phases if t['card']==card and t['clip']==r['clip'] and t['center']==r['center'] and t['n']==r['n']]
                    assert len(found)==int(r['n'])-1
                    assert total(found,'sse0')==int(b['sse']) and total(found,'sse')==int(r['sse'])
                detail.append([card,*key(r),r.get('tag',''),r['cells'],*[change(int(r[k]),int(b[k])) for k in ('sse','edge','temporal','bad')],r['fix'],r['harm']])
    save(export,'summary','card source subset method batches win tie loss sse l1 edge temporal bad best best_clip best_center worst worst_clip worst_center without_top fix harm cuts',summary)
    save(export,'changes','card clip center n group tag cells sse edge temporal bad fix harm',detail)

if __name__=='__main__':summarize(Path(sys.argv[1]))
