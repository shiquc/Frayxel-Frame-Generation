"""Check actual D3D11 cut flags and verify probe output against the original DLL."""
from pathlib import Path
from itertools import islice
import csv
import argparse
import cv2
import numpy as np

from experiments.bursts.scan import frames, endpoints, rgba, variants, mae
from experiments.coverage.diagnose import flow_grid


def check(args):
    with args.dest.open("w",newline="") as f:
        writer = csv.writer(f,lineterminator="\n")
        writer.writerow("clip start n adapter cut pattern reference_steps".split())
        for name,center in [('5',220),('6',60),('network-selection',316),('10',412),('12',560),('20',260)]:
            path = args.clips/(name+'.mp4')
            if not path.exists():
                path = args.clips/'extra'/path.name
            stream = frames(path)
            seq = list(islice(stream,center-4,center+13))
            stream.close()
            for card in [1,0]:
                with variants(args.engines, card, ['base','probe'], False) as gpus:
                    for offset in [-4,0,4]:
                        for n in (2,3,4,6):
                            window = seq[4+offset:4+offset+n+1]
                            a,b,out = endpoints(window)
                            rgba(gpus['base'],a,b,n,out)
                            test = np.empty_like(out)
                            rgba(gpus['probe'],a,b,n,test)
                            if not np.array_equal(test,out):
                                raise ValueError((name,offset,card,n))
                            grid = flow_grid(gpus['probe'],a.shape,0)
                            cut = (grid[...,0]>=16384)
                            if cut.any()!=cut.all():
                                raise ValueError('inconsistent cut')
                            pattern = ''.join('A' if np.array_equal(x,a) else 'B' if np.array_equal(x,b) else '-' for x in out)
                            steps = '/'.join(str(mae(u,v)) for u,v in zip(window,window[1:]))
                            writer.writerow([name,center+offset,n,card,int(cut.all()),pattern,steps])
            print(name,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('clips','engines','dest'):
        p.add_argument(arg,type=Path)
    cv2.setNumThreads(2)
    check(p.parse_args())
