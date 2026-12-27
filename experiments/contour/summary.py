"""Keep per-clip counts and pair each timing with its own release baseline."""
from collections import defaultdict
from contextlib import ExitStack
import csv
from pathlib import Path
from statistics import median
import sys

from experiments.panel.summary import aggregate


def cross(root, dest):
    with (Path(__file__).parents[1]/'showcase080/results/sources.csv').open(encoding='utf-8-sig') as f:
        games = {r['id']:r['game'] for r in csv.DictReader(f)}
    groups = defaultdict(dict)
    for run in ('cross', 'cross3'):
        with (root/run/'games.csv').open() as f:
            rows = list(csv.DictReader(f))
        baseline = [r for r in rows if r['method']=='base']
        if run == 'cross':
            reference = baseline
        elif baseline != reference:
            raise ValueError('Mismatched release results')
        for r in rows:
            if run != 'cross' and r['method']=='base':
                continue
            group = groups[r['id'], r['method']]
            key = r['start'], r['n'], r['slot']
            if key in group:
                raise ValueError((run,key))
            group[key] = r
    with (dest/'cross.csv').open('w', encoding='utf-8', newline='') as f:
        log = csv.writer(f, lineterminator='\n')
        log.writerow('id game method frames abs_rgb changed fixed broken'.split())
        for tag, game in games.items():
            base = groups[tag,'base']
            for method in ('base','edge','line','span','joint','verify'):
                data = groups[tag,method]
                if len(data)!=64 or data.keys()!=base.keys():
                    raise ValueError((tag,method))
                log.writerow([tag,game,method,len(data),*(sum(int(r[k]) for r in data.values())
                             for k in ('abs_rgb','changed','fixed','broken'))])


def summarize(work, dest):
    dest.mkdir(parents=True, exist_ok=True)
    cross(work[0].parent, dest)
    with ExitStack() as stack:
        tables = {}
        for name, fields in {
            'time': 'case n rounds p50_ms p95_ms', 'cells': 'zone pixels abs_gray bad32',
            'frames': 'clip n frames abs_rgb fixed broken', 'areas': 'clip n zone stable bad abs_gray',
            'synthetic':'vertical opacity zone pixels abs_rgb'
        }.items():
            stream = stack.enter_context((dest/(name+'.csv')).open('w', newline=''))
            tables[name] = csv.writer(stream, lineterminator='\n')
            tables[name].writerow(('run card scope method '+fields).split())
        for folder in work:
            for scope in ('all','other','adj','cells','time'):
                for card in (1,0):
                    aggregate(folder/f'{scope}-{card}.csv', tables)
            aggregate(folder/'synth.csv', tables)
    with (dest/'stress.csv').open('w', newline='') as out:
        log = csv.writer(out, lineterminator='\n')
        log.writerow(['run','method','pixels','bad'])
        for folder in work:
            with (folder/'stress.csv').open() as f:
                rows = list(csv.DictReader(f))
            for m in dict.fromkeys(r['method'] for r in rows):
                log.writerow([folder.name, m, *(sum(int(r[k]) for r in rows if r['method']==m)
                                                for k in ('pixels', 'bad'))])
    with (dest/'time.csv').open() as f:
        rows = list(csv.DictReader(f))
    by_case = {(r['run'],r['card'],r['case'],r['n'],r['method']):float(r['p50_ms']) for r in rows}
    changes = defaultdict(list)
    for (run,card,scene,n,method), ms in by_case.items():
        if method != 'base':
            base = by_case[run,card,scene,n,'base']
            changes[run,card,n,method].append((ms-base,100*(ms/base-1)))
    for key, values in changes.items():
        assert len(values)==6
        dt, pct = zip(*values)
        print(*key, 'median ms, %, worst ms, %', *(round(v,4) for v in
              (median(dt), median(pct), max(dt), max(pct))))


if __name__ == '__main__':
    summarize([Path(path) for path in sys.argv[2:]], Path(sys.argv[1]))
