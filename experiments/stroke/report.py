"""Recalculate per-frame and per-region totals. No GPU required."""
import csv
from collections import defaultdict
from pathlib import Path
import statistics as stats
import sys


def report(path):
    data = list(csv.DictReader(path.open(encoding='utf8')))
    print(path.name)
    if 'flow' in data[0]:
        samples = defaultdict(list)
        for row in data:
            samples[row['case'],row['n'],row['method']].append(float(row['flow'])+float(row['fusion']))
        for method in dict.fromkeys(r['method'] for r in data):
            if method=='base':
                continue
            for n in ('2','4'):
                for fn in (stats.median,lambda s:sorted(s)[(len(s)*95-1)//100]):
                    ratios = [100*(fn(s)/fn(samples[tag,n,'base'])-1)
                              for (tag,k,m),s in samples.items() if k==n and m==method]
                    print(method,n,round(stats.median(ratios),2),[round(i,2) for i in ratios])
        return
    for method in dict.fromkeys(r['method'] for r in data):
        subset = [r for r in data if r['method']==method]
        areas = defaultdict(int)
        frames = {}
        for row in subset:
            areas[row['region']] += int(row['bad'])
            frames[row['tag'],row['start'],row['n'],row['slot']] = row
        totals = [sum(int(r[k] or 0) for r in frames.values()) for k in ['mae_sum','fixed','broken']]
        if method=='base':
            ref = totals[0]
        print(method,len(frames),totals,round(100*(totals[0]/ref-1),5) if ref else '-',dict(areas))


if __name__=='__main__':
    for name in sys.argv[1:]:
        report(Path(name))
