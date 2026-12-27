"""Retain per-clip totals. Paired trial rounds are compared to the same base."""
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

from experiments.hudparts.report081 import COUNTS, total
from experiments.hudparts.summary import read, write


def summarize(folders,dest):
    dest.mkdir(parents=True,exist_ok=True)
    results,areas,times,controls,transitions = [],[],[],[],[]
    for card in ('1','0'):
        for scope,expected in COUNTS.items():
            data = defaultdict(dict)
            for root in folders:
                path = root/('trial'+card)/(scope+'.csv')
                if not path.exists():
                    continue
                for r in read(path):
                    key = r['case'],r['start'],r['n'],r['slot']
                    group = data[r['method']]
                    if key in group and group[key]!=r:
                        raise ValueError((path,key))
                    group[key]=r
            if not data:
                continue
            if len(data['base'])!=expected:
                raise ValueError((card,scope,len(data['base'])))
            for m,rows in data.items():
                if rows.keys()!=data['base'].keys():
                    raise ValueError((card,scope,m))
                for tag in ['*',*dict.fromkeys(k[0] for k in rows)]:
                    selection = [k for k in rows if tag=='*' or k[0]==tag]
                    group = [rows[k] for k in selection]
                    base = [data['base'][k] for k in selection]
                    delta = [int(p['sse'])-int(q['sse']) for p,q in zip(group,base)]
                    pct = [100*d/max(1,int(q['sse'])) for d,q in zip(delta,base)]
                    worst = max(range(len(delta)),key=pct.__getitem__)
                    sse0,sse = total(base,'sse'),total(group,'sse')
                    gain = round(100*(1-sse/sse0),6) if sse0 else ''
                    results.append([card,scope,tag,m,len(group),sse,gain,total(group,'l1'),
                                    sum(x<0 for x in delta),sum(x>0 for x in delta),sum(x>0.1 for x in pct),
                                    total(group,'fixed'),total(group,'broken'),round(pct[worst],6),*selection[worst]])
                    if tag=='*':
                        lite = [int(data['lite'][k]['sse'])-int(data['base'][k]['sse']) for k in selection]
                        transitions.append([card,scope,m,sum(a>0 and b<=0 for a,b in zip(lite,delta)),
                                            sum(a<=0 and b>0 for a,b in zip(lite,delta)),
                                            sum(a>0 and b>0 for a,b in zip(lite,delta))])
                        for zone in list(group[0])[10:]:
                            old,new = total(base,zone),total(group,zone)
                            if old:
                                areas.append([card,scope,m,zone,old,new,round(100*(1-new/old),5)])
        for id_,root in enumerate(folders,1):
            folder = root/('trial'+card)
            if (folder/'cells.csv').exists():
                cells = read(folder/'cells.csv')
                for m in dict.fromkeys(r['method'] for r in cells):
                    items = [r for r in cells if r['method']==m]
                    assert len(items)==COUNTS['match']
                    full = [r for r in read(folder/'match.csv') if r['method']==m]
                    assert [r['bar'] for r in items] == [r['bar'] for r in full]
                    for zone in ('rim','glass'):
                        old = total([r for r in cells if r['method']=='base'],zone)
                        new = total(items,zone)
                        areas.append([card,'match',m,zone,old,new,round(100*(1-new/old),5)])
            if (folder/'fence.csv').exists():
                rows = read(folder/'fence.csv')
                for m in dict.fromkeys(r['method'] for r in rows):
                    items = [r for r in rows if r['method']==m]
                    assert len(items)==24
                    controls.append([card,id_,m,total(items,'pixels'),total(items,'bad')])
            for path in sorted(folder.glob('time*.csv')):
                groups = defaultdict(list)
                for row in read(path):
                    groups[row['case'],row['n'],row['method']].append(float(row['flow'])+float(row['fusion']))
                by_mode = defaultdict(list)
                for (scene,n,m),v in groups.items():
                    assert len(v)==int(path.stem[4:])
                    p = median(v)
                    base = median(groups[scene,n,'base'])
                    lite = median(groups[scene,n,'lite'])
                    diffs = p-base,100*(p/base-1),p-lite,100*(p/lite-1)
                    by_mode[n,m].append(diffs)
                    times.append([card,id_,scene,n,m,len(v),round(p,6),*[round(d,6) for d in diffs]])
                for (n,m),values in by_mode.items():
                    assert len(values)==6
                    if m!='base':
                        print(card,id_,path.stem,n,m,*[round(median(col),5) for col in zip(*values)])
    write(dest,'scores','card scope clip method frames sse reduction_pct l1 better worse over_0_1_pct fixed broken worst_pct case start n slot',results)
    write(dest,'areas','card scope method zone base_l1 l1 reduction_pct',areas)
    write(dest,'transitions','card scope method resolved_vs_lite new_vs_lite remaining_from_lite',transitions)
    write(dest,'fence','card run method pixels bad',controls)
    write(dest,'timing','card run clip n method rounds p50_ms delta_ms delta_pct vs_lite_ms vs_lite_pct',times)


if __name__=='__main__':
    summarize([Path(x) for x in sys.argv[2:]],Path(sys.argv[1]))
