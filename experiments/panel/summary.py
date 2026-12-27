"""Reduce local raw results to portable tables, without distributing images."""
from collections import defaultdict
import csv
from pathlib import Path
import statistics
import sys


def aggregate(path, log):
    with path.open(encoding='utf8') as f:
        rows = list(csv.DictReader(f))
    scope, _, card = path.stem.partition('-')
    for method in dict.fromkeys(r['method'] for r in rows):
        data = [r for r in rows if r['method']==method]
        prefix = [path.parent.name, card or '1', scope, method]
        if scope=='time':
            timing = defaultdict(list)
            for r in data:
                timing[r['case'],r['n']].append(float(r['flow'])+float(r['fusion']))
            for key,t in timing.items():
                log['time'].writerow([*prefix,*key,len(t),round(statistics.median(t),6),
                                     round(sorted(t)[(95*len(t)-1)//100],6)])
            continue
        if scope in ('other','all','adj'):
            grouped = defaultdict(list)
            for r in data:
                grouped[r['tag'],r['n']].append(r)
            expected = {'other':600,'all':960,'adj':100}
            count = 0
            for key,recs in grouped.items():
                frames = {(r['start'],r['slot']):r for r in recs}
                count += len(frames)
                totals = [sum(int(r[field]) for r in frames.values()) if scope!='adj' else ''
                          for field in ('mae_sum','fixed','broken')]
                log['frames'].writerow([*prefix,*key,len(frames),*totals])
                for box in ('bar','strip','aim','board','chat','name','quest','hp'):
                    roi = [r for r in recs if r['region']==box]
                    if roi:
                        log['areas'].writerow([*prefix,*key,box,sum(int(r['stable']) for r in roi),
                                               sum(int(r['bad']) for r in roi),
                                               sum(int(r['roi_sum']) for r in roi) if scope!='adj' else ''])
            assert count==expected[scope],(path,method,count)
            continue
        if scope=='cells':
            assert len(data)==48
            for area in ('rim','glass','vary','bar'):
                roi = [r for r in data if r['area']==area]
                log['cells'].writerow([*prefix,area,*(sum(int(r[k]) for r in roi)
                                          for k in ('count','abs_gray','bad32'))])
        if scope=='synth':
            grouped = defaultdict(list)
            for r in data:
                grouped[r['vertical'],r['alpha'],r['zone']].append(r)
            for key,recs in grouped.items():
                log['synthetic'].writerow([*prefix,*key,sum(int(r['pixels']) for r in recs),
                                            sum(int(r['abs_rgb']) for r in recs)])


if __name__=='__main__':
    from contextlib import ExitStack
    work,dest = map(Path,sys.argv[1:])
    dest.mkdir(parents=True,exist_ok=True)
    with ExitStack() as stack:
        log = {}
        for name,fields in {'time':'case n rounds p50_ms p95_ms','cells':'zone pixels abs_gray bad32',
                            'frames':'clip n frames abs_rgb fixed broken','areas':'clip n zone stable bad abs_gray',
                            'synthetic':'vertical opacity zone pixels abs_rgb'}.items():
            stream = stack.enter_context((dest/(name+'.csv')).open('w',newline=''))
            log[name] = csv.writer(stream,lineterminator='\n')
            log[name].writerow(('run card scope method '+fields).split())
        for folder in ('first','bands','check','postcheck','strict','compare'):
            for path in sorted((work/folder).glob('*.csv')):
                aggregate(path,log)
