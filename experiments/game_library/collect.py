"""Combine per-clip scores, verifying all source files and paired records."""
import argparse
import csv
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent


def collect(clips, scores, dest):
    meta, results = [], []
    with (HERE/'sources.csv').open() as f:
        sources = list(csv.DictReader(f))
    for r in sources:
        key = r['id']
        with (scores/(key+'.csv')).open() as f:
            info, *rows = list(csv.reader(f))
        if (info[:2] != [key, r['game']] or info[5] != r['frames'] or
                len(rows) != 2*int(info[7]) or
                hashlib.sha256((clips/(key+'.mp4')).read_bytes()).hexdigest() != info[8]):
            raise ValueError(key)
        meta.append(info)
        for a, b in zip(rows[::2], rows[1::2]):
            if a[:10] != b[:10] or a[:2] != info[:2] or (a[10], b[10]) != ('base', 'guard'):
                raise ValueError((a,b))
            results.append(a[:10]+a[11:]+b[11:])
    dest.mkdir(exist_ok=True, parents=True)
    for name, fields, data in [
        ('inventory', 'id game width height fps frames eligible selected sha256', meta),
        ('windows', 'id game start criterion gray_mae dx dy support width height base_sse base_extra base_missing base_temporal guard_sse guard_extra guard_missing guard_temporal', results)
    ]:
        with (dest/(name+'.csv')).open('w',newline='') as f:
            wr = csv.writer(f,lineterminator='\n')
            wr.writerow(fields.split())
            wr.writerows(data)
    print('sources, frames, eligible, selected', len(meta), sum(int(r[5]) for r in meta),
          sum(int(r[6]) for r in meta),len(results))
    for row in results:
        if row[10:14]!=row[14:18]:
            print('different', row)
    print('total SSE, extra, missing, temporal')
    print([sum(int(r[i]) for r in results) for i in range(10,18)])


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for name in ('clips','scores','dest'):
        p.add_argument(name,type=Path)
    args = p.parse_args()
    collect(args.clips,args.scores,args.dest)
