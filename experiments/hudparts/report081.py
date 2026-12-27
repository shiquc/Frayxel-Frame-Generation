"""Reduce individual 0.8.1 comparisons to per-clip and pooled statistics."""
from collections import defaultdict
from pathlib import Path
import sys

from experiments.hudparts.summary import read, write
from experiments.hudparts.compare081 import historical, ROOT
from experiments.pan_luma.follow import fast

COUNTS = dict(index=104,match=50,all=960,other=600,cross=640,high=784)


def total(rows,field):
    return sum(int(r[field]) for r in rows if r[field])


def report(root, dest):
    dest.mkdir(exist_ok=True,parents=True)
    frames,regions = [],[]
    archive = historical()
    source = read(ROOT/'experiments/pan_luma/results/windows.csv')
    pans = {r['clip'] for r in source if fast(r) and (r['clip'],int(r['start']),2,1) in archive}
    assert len(pans)==8
    for scope,count in COUNTS.items():
        bygroup = defaultdict(list)
        for card in ('1','0'):
            rows = read(root/card/(scope+'.csv'))
            assert len(rows)==count*3
            for i in range(0,len(rows),3):
                batch = rows[i:i+3]
                assert [r['method'] for r in batch]==['081','lite','trim']
                assert len({tuple(r[k] for k in ('case','start','n','slot','pixels')) for r in batch})==1
                tag = batch[0]['case']
                for group in [tag,'*']:
                    bygroup[card,group].append(batch)
                    bygroup['*',group].append(batch)
                if scope=='index':
                    for typ in (['pan'] if tag in pans else ['normal']):
                        bygroup['*',typ].append(batch)
                    if tag!='6':
                        bygroup['*','without6'].append(batch)
        for (card,tag),data in bygroup.items():
            orig,lite,trim = zip(*data)
            for candidate in (lite,trim):
                m = candidate[0]['method']
                diff = [int(b['sse'])-int(a['sse']) for a,b in zip(orig,candidate)]
                relative = [d/max(1,int(a['sse'])) for a,d in zip(orig,diff)]
                worst = max(range(len(data)),key=relative.__getitem__)
                wr = orig[worst]
                sse0,sse = total(orig,'sse'),total(candidate,'sse')
                l10,l1 = total(orig,'l1'),total(candidate,'l1')
                prefix = [scope,card,tag,m]
                frames.append([*prefix,len(data),sum(v<0 for v in diff),sum(v==0 for v in diff),
                               sum(v>0 for v in diff),sum(v>0.001 for v in relative),sum(v>0.01 for v in relative),
                               sse0,sse,round(sse0/sse,9) if sse else '',l10,l1,
                               total(candidate,'fixed'),total(candidate,'broken'),round(relative[worst]*100,6),
                               wr['case'],wr['start'],wr['n'],wr['slot']])
                if tag=='*':
                    for key in list(orig[0])[11:]:
                        a,b = total(orig,key),total(candidate,key)
                        if a:
                            regions.append([*prefix,key,a,b,round(100*(1-b/a),6)])
                    print(*prefix,round(sse0/sse,7),frames[-1][5:10],frames[-1][-5:])
    write(dest,'versus081','scope card clip method frames better equal worse over_0_1_pct over_1_pct '
          'release_sse sse quality_index release_l1 l1 fixed broken worst_sse_pct case start n slot',frames)
    write(dest,'areas081','scope card clip method zone release_l1 l1 reduction_pct',regions)


if __name__=='__main__':
    report(Path(sys.argv[1]),Path(sys.argv[2]))
