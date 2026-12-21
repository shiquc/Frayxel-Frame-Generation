"""Read back original and generated pixels for local visual regression review."""
import argparse
from pathlib import Path
from itertools import islice

import cv2
import numpy as np

from experiments.bursts.scan import frames, endpoints, rgba, variants


def render(args):
    args.out.mkdir(exist_ok=True, parents=True)
    with variants(args.engines,args.adapter,['base'],False) as gpus:
        for case in args.cases:
            name, start, slot = case.split('/')
            start, slot = int(start), int(slot)
            path = args.clips/(name+'.mp4')
            if not path.exists():
                path = args.clips/'extra'/path.name
            stream = frames(path)
            seq = list(islice(stream,start,start+5))
            stream.close()
            a,b,out = endpoints(seq)
            rgba(gpus['base'],a,b,4,out)
            rgb = out[slot-1,:,:,:3].copy()
            h,w = rgb.shape[:2]
            error = cv2.absdiff(rgb,seq[slot]).mean(2).astype(np.float32)
            score = cv2.blur(error,(96,96))
            y,x = np.unravel_index(score.argmax(),score.shape)
            x = min(w-256,max(0,x-128))
            y = min(h-192,max(0,y-96))
            print(case,x,y,round(float(error[y:y+192,x:x+256].mean()),2),flush=True)
            images = [seq[0],seq[slot],rgb,seq[4]]
            thumb = [cv2.resize(im,(256,round(256*h/w)),interpolation=cv2.INTER_AREA) for im in images]
            detail = [im[y:y+192,x:x+256] for im in images]
            view = np.vstack((np.hstack(thumb),np.hstack(detail)))
            ok, data = cv2.imencode('.png',cv2.cvtColor(view,cv2.COLOR_RGB2BGR))
            if not ok:
                raise ValueError(case)
            data.tofile(args.out/('-'.join(case.split('/'))+'.png'))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('clips','engines','out'):
        p.add_argument(arg,type=Path)
    p.add_argument('cases',nargs='+')
    p.add_argument('--adapter',type=int,default=1)
    cv2.setNumThreads(2)
    render(p.parse_args())
