import csv
import sys
from pathlib import Path
from statistics import mean,median

out=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[3]/'build/film091/bands'


def stats(data,field):
    modes=sorted({int(r['mode']) for r in data})
    refs={r['name']:float(r[field]) for r in data if r['mode']=='0'}
    for m in modes[1:]:
        rows=[r for r in data if int(r['mode'])==m]
        assert len(rows)==len(refs) and set(refs)=={r['name'] for r in rows}
        diff=[float(r[field])-refs[r['name']] for r in rows]
        ratio=100*mean(diff)/mean(refs.values())
        print(f'{m} {ratio:+.3f}% {sum(v<0 for v in diff)}/{sum(v>0 for v in diff)}',end='   ')
    print()


def quality(path):
    rows=list(csv.DictReader(path.open()))
    key='region' if rows[0]['region'] else 'all'
    print(path.stem,key,end=' ')
    stats(rows,key)
    if key=='region':
        print(' outside',end=' ')
        stats(rows,'outside')
    if path.stem.startswith(('angles','overlay','hold','lines','fresh')):
        idx=2 if path.stem.startswith(('hold','lines')) else 0
        for val in sorted({r['name'].split('_')[idx] for r in rows}):
            sub=[r for r in rows if r['name'].split('_')[idx]==val]
            print(' '+val,end=' ')
            stats(sub,key)


def timing(path):
    rows=list(csv.DictReader(path.open()))
    for name,n in sorted({(r['name'],r['n']) for r in rows}):
        part=[r for r in rows if r['name']==name and r['n']==n]
        modes=sorted({int(r['mode']) for r in part})
        time={(r['rep'],int(r['mode'])):float(r['flow'])+float(r['fusion']) for r in part}
        ids={r['rep'] for r in part}
        assert len(time)==len(ids)*len(modes) and len(ids)==20
        print(path.stem,name,n,'%.3f'%median(time[i,0] for i in ids),
              *(f'{m}:{median(time[i,m]-time[i,0] for i in ids):+.3f}' for m in modes[1:]))


if __name__=='__main__':
    for file in sorted(out.glob('*.csv')):
        if file.name!='repeat.csv':
            (timing if file.stem.startswith('time') else quality)(file)
