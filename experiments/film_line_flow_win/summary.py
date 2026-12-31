"""Ratio of mean errors, not an average of percentage changes. Input is a directory of CSV files."""
from pathlib import Path
import csv
from statistics import mean, median
import sys

folder=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[2]/'build/film091'


def quality(file, subset=None):
    rows=list(csv.DictReader(file.open()))
    if subset:
        rows=[r for r in rows if r['name'].startswith(subset)]
    metric='region' if rows[0]['region'] else 'mae'
    base={r['name']:float(r[metric]) for r in rows if r['mode']=='0'}
    print(file.stem,subset or '',metric,len(base),'base',round(mean(base.values()),5))
    for mode in sorted(set(r['mode'] for r in rows)-{'0'}):
        tests=[r for r in rows if r['mode']==mode]
        assert len(tests)==len(base) and set(base)=={r['name'] for r in tests}
        diff=[float(r[metric])-base[r['name']] for r in tests]
        rel=[e/base[r['name']] for e,r in zip(diff,tests)]
        print(mode,'%+.3f%%'%(100*mean(diff)/mean(base.values())),
              'median %+.3f%%'%(median(rel)*100),
              'better',sum(x<0 for x in diff),'worse',sum(x>0 for x in diff),
              'gate',sum(float(r['gate'])>.0001 for r in tests),
              'line',sum(max(float(r['cx']),float(r['cy']))>.006 for r in tests))


def timing(file):
    rows=list(csv.DictReader(file.open()))
    for scene,n in sorted({(r['name'],r['n']) for r in rows}):
        tests={(r['mode'],r['rep']):r for r in rows if r['name']==scene and r['n']==n}
        modes=sorted({m for m,_ in tests})
        ids=sorted({i for _,i in tests})
        assert len(ids)==20 and len(tests)==len(ids)*len(modes)
        def gpu(m,i):
            row=tests[m,i]
            return float(row['flow'])+float(row['fusion'])
        total=median(gpu('0',i) for i in ids)
        values=[median(gpu(m,i)-gpu('0',i) for i in ids) for m in modes[1:]]
        print(file.stem,scene,n,'base %.3f'%total,*(f'{m}:{v:+.3f}' for m,v in zip(modes[1:],values)))


if __name__=='__main__':
    for path in sorted(folder.glob('*.csv')):
        if path.stem.startswith(('active','time')):
            timing(path)
        else:
            quality(path)
            if path.stem.startswith('overlay'):
                for part in ('20_', '50_', '85_'):
                    quality(path,part)
            if path.stem.startswith(('hold','lines')):
                for part in ('flat','tilted','depth'):
                    quality(path,part)
