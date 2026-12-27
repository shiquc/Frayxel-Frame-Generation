"""Collect paired results, checking that repeated runs agree."""
from pathlib import Path
import csv
import sys
from experiments.coarse_keep.summary import read, quality, timing

def save(folder,name,fields,rows):
    with (folder/(name+'.csv')).open('w',newline='') as f:
        log=csv.writer(f,lineterminator='\n')
        log.writerow(fields.split())
        log.writerows(rows)

def summarize(work,dest):
    dest.mkdir(exist_ok=True,parents=True)
    scores,ms,trace,summary=[],[],[],[]
    for card in ('0','1'):
        ref={}
        frames={}
        for part in (['trace','first','select'] if card=='0' else ['first','select']):
            folder=work/(part+card)
            for item in read(folder/'trace.csv'):
                key=item['i'],item['gap'],item['method']
                if key in ref:
                    assert ref[key]==item
                else:
                    ref[key]=item
                    trace.append([card,*item.values()])
            if part=='trace':continue
            for name,count in [('wall',264),('game',104),('pan',42)]:
                path=folder/(name+'.csv')
                data=read(path)
                base=[r for r in data if r['method']=='base']
                assert len(base)==count
                assert frames.setdefault(name,base)==base
                for m in dict.fromkeys(r['method'] for r in data if r['method']!='base'):
                    test=[r for r in data if r['method']==m]
                    assert len(test)==count
                    for a,b in zip(base,test):
                        assert list(a.values())[:5]==list(b.values())[:5]
                    if m=='safe':
                        for tag in ('turn','slow','game','pan'):
                            subset=[(a,b) for a,b in zip(base,test) if a['group']==tag]
                            if not subset:continue
                            for n in ('2','4'):
                                items=[(a,b) for a,b in subset if a['n']==n]
                                if not items:continue
                                def sumcol(i,k):return sum(int(pair[i][k]) for pair in items)
                                summary.append([card,tag,n,len(items),*[sumcol(i,k) for k in ('sse','l1','area','strong','weak') for i in (0,1)]])
                scores.extend([card,*row] for row in quality(path))
        for job in ('bench','turns'):
            ms.extend([card,job,*r] for r in timing(work/('select'+card)/(job+'.csv')))
    save(dest,'scores','card group gap method frames sse_gain l1_gain area_gain bad_gain weak_gain improved worse over1 worst_pct clip start slot changed',scores)
    save(dest,'timing','card group method n delta_ms delta_pct',ms)
    save(dest,'trace','card i gap method expected forward5 forward4 forward3 forward2 forward1 forward0 backward0 darkest_x source_x contrast',trace)
    save(dest,'totals','card group gap frames sse_base sse_safe l1_base l1_safe area_base area_safe strong_base strong_safe weak_base weak_safe',summary)

if __name__=='__main__':
    summarize(Path(sys.argv[1]),Path(sys.argv[2]))
