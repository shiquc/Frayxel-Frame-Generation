"""Aggregate pixel-weighted metrics and count distinct frames for the real clips."""
import csv
from collections import defaultdict
from pathlib import Path
import sys

from experiments.stroke.report import report


def stats(path):
    rows = list(csv.DictReader(path.open(encoding='utf8')))
    methods = list(dict.fromkeys(r['method'] for r in rows))
    print(path.name,*methods)
    if path.stem.startswith(('all-','other-','adj-','time-')):
        report(path)
        if not path.stem.startswith('all-'):
            return
        rows = [r for r in rows if r['region']=='bar']
        keys, field = ['tag'],'roi_sum'
    elif path.stem.startswith('cells-'):
        keys, field = ['area'],'abs_gray'
    elif path.stem.startswith('stress'):
        keys, field = [],'bad'
    else:
        keys, field = ['vertical','alpha','zone'],'abs_rgb'
    values = defaultdict(lambda: defaultdict(int))
    for r in rows:
        key = tuple(r[k] for k in keys)
        values[key][r['method']] += int(r[field])
    for key,group in values.items():
        base = group['base']
        print(*key,base,*[round(100*(group[m]/base-1),2) if base else group[m] for m in methods[1:]])


if __name__=='__main__':
    for name in sys.argv[1:]:
        stats(Path(name))
