"""Check repeated baselines, count each slot once and retain per-scene GPU measurements."""
from collections import defaultdict
import csv
from pathlib import Path
from statistics import median
import sys


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def write(dest,name,cols,records):
    with (dest/(name+'.csv')).open('w',newline='') as f:
        log = csv.writer(f,lineterminator='\n')
        log.writerow(cols.split())
        log.writerows(records)


def quality(folders,dest):
    fields = 'rgb fixed broken diff strip bar rim glass aim board chat quest title name hp skill jack lock buttons mark'
    results = []
    for card in '10':
        for scope,count in [('match',50),('icons',30),('quick',36),('other',600),('all',960),('offsets',120),('cross',640)]:
            if card=='0' and scope in ('offsets','cross'):
                continue
            records = defaultdict(dict)
            for folder in folders:
                for path in sorted(folder.glob(f'*{card}/{scope}.csv')):
                    for row in read(path):
                        data = records[row['method']]
                        key = row['case'],row['start'],row['n'],row['slot']
                        vals = tuple(int(row[k]) if row[k] else None for k in fields.split())
                        if key in data and data[key]!=vals:
                            raise ValueError((path,key,row['method'],data[key],vals))
                        data[key] = vals
            if len(records['base'])!=count:
                raise ValueError((card,scope,len(records['base'])))
            for method, data in records.items():
                assert data.keys()==records['base'].keys(),(card,scope,method,len(data))
                groups = defaultdict(list)
                for (tag,start,n,j),row in data.items():
                    groups[tag,n].append(row)
                for (tag,n),rows in groups.items():
                    stats = [sum(column) if column[0] is not None else '' for column in zip(*rows)]
                    results.append([card,scope,tag,n,method,len(rows),*stats])
    write(dest,'quality','card scope case n method frames '+fields,results)


def controls(root,dest):
    fence,risk = [],[]
    for card in '10':
        folder = root/('audit'+card)
        groups = defaultdict(list)
        for row in read(folder/'fence.csv'):
            groups[row['method']].append(row)
        for m,rows in groups.items():
            assert len(rows)==24
            fence.append([card,m,sum(int(r['pixels']) for r in rows),sum(int(r['bad']) for r in rows)])
        for row in read(folder/'risk.csv'):
            risk.append([card,*row.values()])
    write(dest,'fence','card method pixels bad',fence)
    write(dest,'risk','card case start n slot method fixed broken',risk)


def timing(folders,dest):
    timings = []
    for card in '10':
        for label,folder,rounds in [('sweep',folders[0],9),('perf',folders[-1],20),('repeat',folders[-1],24)]:
            path = folder/(label+card)/f'time{rounds}.csv'
            by_case = defaultdict(list)
            for row in read(path):
                by_case[row['case'],row['n'],row['method']].append(float(row['flow'])+float(row['fusion']))
            changes = defaultdict(list)
            for (scene,n,m),values in by_case.items():
                assert len(values)==rounds
                p50 = median(values)
                base = median(by_case[scene,n,'base'])
                dt,pct = p50-base,100*(p50/base-1)
                changes[n,m].append((dt,pct))
                p95 = sorted(values)[(95*rounds-1)//100]
                timings.append([card,label,scene,n,m,rounds,*(round(v,6) for v in (p50,p95,dt,pct))])
            for (n,m),pairs in changes.items():
                assert len(pairs)==6
                dt,pct = zip(*pairs)
                print(label,card,n,m,*(round(v,4) for v in (median(dt),median(pct),max(dt),max(pct))))
    write(dest,'time','card run case n method rounds p50_ms p95_ms delta_ms delta_pct',timings)


if __name__=='__main__':
    dest,*roots = map(Path,sys.argv[1:])
    dest.mkdir(exist_ok=True,parents=True)
    quality(roots,dest)
    controls(roots[-1],dest)
    timing(roots,dest)
