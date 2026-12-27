"""Aggregate the raw rows once per output slot, not once per score rectangle."""
import csv
from collections import defaultdict
from pathlib import Path
import statistics
import sys


def summarize(work, out):
    out.mkdir(exist_ok=True, parents=True)
    with (out/'quality.csv').open('w',newline='') as q, (out/'timing.csv').open('w',newline='') as t:
        quality = csv.writer(q,lineterminator='\n')
        timing = csv.writer(t,lineterminator='\n')
        quality.writerow('run card scope clip n method frames rgb_abs fixed broken roi stable bad gray_abs'.split())
        timing.writerow('run card case n method rounds p50_ms p95_ms'.split())
        for name in ('screen','motion','final','narrow'):
            for path in sorted((work/name).glob('*-?.csv')):
                scope,card = path.stem.split('-')
                with path.open(encoding='utf8') as f:
                    rows = list(csv.DictReader(f))
                if scope=='time':
                    samples = defaultdict(list)
                    for r in rows:
                        samples[r['case'],r['n'],r['method']].append(float(r['flow'])+float(r['fusion']))
                    for key,times in samples.items():
                        timing.writerow([name,card,*key,len(times),round(statistics.median(times),6),
                                         round(sorted(times)[(95*len(times)-1)//100],6)])
                    continue
                groups = defaultdict(list)
                for r in rows:
                    groups[r['tag'],r['n'],r['method'],r['region']].append(r)
                for (clip,n,method,area),group in groups.items():
                    def summed(key):
                        return sum(int(r[key]) for r in group) if group[0][key] else ''
                    assert len(group)==len({(r['start'],r['slot']) for r in group})
                    quality.writerow([name,card,scope,clip,n,method,len(group),summed('mae_sum'),
                                      summed('fixed'),summed('broken'),area,summed('stable'),
                                      summed('bad'),summed('roi_sum')])


if __name__=='__main__':
    summarize(Path(sys.argv[1]),Path(sys.argv[2]))
