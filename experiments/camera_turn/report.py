"""Regenerate compact tables from external raw runs and validate controls."""
from pathlib import Path
import sys
from experiments.coarse_keep.summary import quality,timing,read
from experiments.coarse_keep.archive import save

def door(work):
    from experiments.coarse_keep.run import wall,gray,cv,np
    panels=np.hsplit(cv.imread(str(work/'images/seam354.png')),3)
    _,seq=next(wall([354]))
    for i,(im,c) in enumerate(zip([*[gray(a) for a in seq],*[cv.cvtColor(a,cv.COLOR_BGR2GRAY) for a in panels[1:]]],
                                  [1040,990,926,836,680,872,872])):
        y,x=(0,0) if i<5 else (190,820)
        v=im[260-y:338-y,c-x-40:c-x+41].mean(0)
        yield ['door',[352,353,354,355,356,'base','verify'][i],c,c-40+v.argmin(),round(np.median(v)-v.min(),3)]

def stats(rows):
    def gain(k,t):
        return round(100*(1-sum(int(r[t]) for r in rows)/sum(int(r[k]) for r in rows)),5)
    changes=[100*(int(r['test'])-int(r['base']))/max(1,int(r['base'])) for r in rows]
    worst=rows[changes.index(max(changes))]
    return [len(rows),gain('base','test'),gain('l1_base','l1_test'),sum(x<0 for x in changes),
            sum(x>0 for x in changes),sum(x>1 for x in changes),round(max(changes),4),worst['clip'],worst['start'],worst['slot']]

def collect(work,out):
    out.mkdir(exist_ok=True)
    scores,ms,trace,other,allrows=[],[],[],[],[]
    for card in ('1','0'):
        baseline={}
        for part in (['screen','local'] if card=='1' else ['final0']):
            folder=work/part
            for row in read(folder/'trace.csv'):
                if row['method']=='base' and part=='local':continue
                trace.append([card,*row.values()])
            for name,count in [('wall',264),('game',104),('pan',42)]:
                path=folder/(name+'.csv')
                data=read(path)
                base=[r for r in data if r['method']=='base']
                assert len(base)==count and baseline.setdefault(name,base)==base
                for key in dict.fromkeys(r['method'] for r in data if r['method']!='base'):
                    tests=[r for r in data if r['method']==key]
                    assert len(tests)==count
                    for a,b in zip(base,tests):
                        assert list(a.values())[:5]==list(b.values())[:5]
                        if key=='off':assert int(b['changed'])==0
                        if key=='verify':
                            allrows.append(dict(card=card,**{k:b[k] for k in ['group','clip','start','n','slot']},
                                        base=a['sse'],test=b['sse'],l1_base=a['l1'],l1_test=b['l1']))
                scores.extend([card,*row] for row in quality(path))
        for name in ['bench','turns']:
            ms.extend([card,name,*row] for row in timing(work/('final'+card)/(name+'.csv')))
    ext=read(work/'other-verify.csv')
    for card in ('1','0'):
        for tag in ['turn','slow','game','pan']:
            subset=[r for r in allrows if r['card']==card and r['group']==tag]
            other.append([card,tag,'*',*stats(subset)])
        rows=[r for r in ext if r['card']==card]
        assert len(rows)==576 and len({(r['clip'],r['start'],r['n'],r['slot']) for r in rows})==576
        for tag in ['*','0','1','3','4','5','6','7','8','9']:
            subset=[r for r in rows if r['clip']==tag or tag=='*']
            assert len(subset)==(576 if tag=='*' else 64)
            other.append([card,'other',tag,*stats(subset)])
    save(out,'scores','card group gap method frames sse_gain l1_gain area_gain bad_gain weak_gain improved worse over1 worst_pct clip start slot changed',scores)
    save(out,'timing','card group method n delta_ms delta_pct',ms)
    save(out,'trace','card i gap method expected forward5 forward4 forward3 forward2 forward1 forward0 backward0 darkest_x source_x contrast',trace)
    save(out,'verify','card group id frames sse_gain l1_gain improved worse over1 worst_pct clip start slot',other)
    data=read(work/'images/position.csv')
    assert len(data)==7
    save(out,'position','target frame center darkest_x contrast',
         [['seam',*r.values()] for r in data]+list(door(work)))

if __name__=='__main__':collect(Path(sys.argv[1]),Path(sys.argv[2]))
