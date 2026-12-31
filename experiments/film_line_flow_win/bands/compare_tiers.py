"""Aggregate mode 128 vs the corresponding tier baseline. Supply extracted CSV directories."""
from pathlib import Path
import csv
import sys
from statistics import mean, median

sets = {
    'real':72, 'transfer':36, 'overlay':72, 'fresh':48,
    'lines':72, 'hold':180, 'angles':72, 'six':72,
}
groups = {
    'game-2x': ['real', 'transfer'],
    'hybrid-2x': ['overlay','fresh'],
    'synthetic-2x': ['lines','hold','angles'],
    'all-2x': [k for k in sets if k!='six'],
    'game-6x': ['six']
}


def read(folder):
    values={}
    for key,count in sets.items():
        with (folder/f'{key}-1.csv').open() as file:
            rows=list(csv.DictReader(file))
        data={mode:{r['name']:r for r in rows if r['mode']==mode} for mode in ('0','128')}
        if len(data['0'])!=count or data['0'].keys()!=data['128'].keys():
            raise ValueError('Missing or unmatched samples for '+key)
        values[key]=[(key,name,r,data['128'][name]) for name,r in data['0'].items()]
    return values


def compare(values,groups=groups):
    for name,keys in groups.items():
        pairs=[pair for key in keys for pair in values[key]]
        for metric in ('all','region','outside'):
            if any(not r[2][metric] for r in pairs):
                continue
            a=[float(r[2][metric]) for r in pairs]
            b=[float(r[3][metric]) for r in pairs]
            rel=[100*(y/x-1) for x,y in zip(a,b)]
            i=max(range(len(rel)),key=rel.__getitem__)
            print(name,metric,len(pairs),f'{mean(a):.4f} -> {mean(b):.4f}',
                  f'{100*(mean(b)/mean(a)-1):+.3f}%', 'median', f'{median(rel):+.3f}%',
                  'improved/tied/worse',sum(t<0 for t in rel),sum(t==0 for t in rel),sum(t>0 for t in rel))
            if rel[i]>0:
                print('  worst',pairs[i][0],pairs[i][1],f'{a[i]:.4f} -> {b[i]:.4f}',f'{rel[i]:+.3f}%')


if __name__=='__main__':
    for folder in sys.argv[1:]:
        print(folder)
        compare(read(Path(folder)))
