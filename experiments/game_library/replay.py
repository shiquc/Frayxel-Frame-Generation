import csv
from pathlib import Path
import argparse

import cv2

from experiments.game_library.check import HERE, evaluate, variants


def replay(clips, engines, adapter, dest):
    cv2.setNumThreads(2)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with (HERE/'windows.csv').open() as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)
    with variants(engines, adapter, ['base', 'guard'], False) as gpus, dest.open('w', newline='') as f:
        wr = csv.writer(f, lineterminator='\n')
        wr.writerow(header)
        for row in rows:
            a, b = evaluate(clips / (row[0]+'.mp4'), int(row[2]), gpus)
            assert list(map(str,a[:2])) == row[8:10] and a[2]=='base' and b[2]=='guard'
            wr.writerow(row[:10]+a[3:]+b[3:])


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('clips',type=Path)
    p.add_argument('engines',type=Path)
    p.add_argument('adapter',type=int)
    p.add_argument('dest',type=Path)
    args = p.parse_args()
    replay(args.clips, args.engines, args.adapter, args.dest)
