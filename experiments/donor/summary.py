"""Summarize only complete runs. Leave all raw measurements outside the repository."""
from collections import Counter
from contextlib import ExitStack
import csv
from pathlib import Path
import sys

from experiments.panel.summary import aggregate


def verify(a, b):
    def baseline(path):
        with path.open() as file:
            return [r for r in csv.DictReader(file) if r['method'] == 'base']
    if baseline(a) != baseline(b):
        raise ValueError(f'Baseline mismatch: {a}, {b}')


def summarize(work, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        tables = {}
        for name, fields in {
            'time': 'case n rounds p50_ms p95_ms', 'cells': 'zone pixels abs_gray bad32',
            'frames': 'clip n frames abs_rgb fixed broken', 'areas': 'clip n zone stable bad abs_gray'
        }.items():
            stream = stack.enter_context((dest/(name+'.csv')).open('w', newline=''))
            tables[name] = csv.writer(stream, lineterminator='\n')
            tables[name].writerow(('run card scope method '+fields).split())
        for scope in ('all','other','adj','cells','time'):
            for card in (1,0):
                filename = f'{scope}-{card}.csv'
                aggregate(work/'ab'/filename, tables)
                if scope == 'time':
                    aggregate(work/'recheck'/filename, tables)
                else:
                    verify(work/'ab'/filename, work/'late'/filename)
                    aggregate(work/'late'/filename, tables)
    for name, fields, metrics in [
        ('halo', ['alpha','zone','method'], ['pixels','bright32','dark32','abs_gray']),
        ('stress', ['method'], ['pixels','bad'])
    ]:
        verify(work/'ab'/(name+'.csv'), work/'late'/(name+'.csv'))
        totals = {}
        for src in ('ab', 'late'):
            with (work/src/(name+'.csv')).open() as raw:
                for row in csv.DictReader(raw):
                    if src == 'late' and row['method'] == 'base':
                        continue
                    key = tuple(row[k] for k in fields)
                    totals.setdefault(key, Counter()).update({k:int(row[k]) for k in metrics})
        with (dest/(name+'.csv')).open('w', newline='') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(fields + metrics)
            for key, sums in totals.items():
                writer.writerow([*key, *(sums[k] for k in metrics)])


if __name__ == '__main__':
    summarize(Path(sys.argv[1]), Path(sys.argv[2]))
