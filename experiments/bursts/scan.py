"""Look for sudden local errors, endpoint repeats and transitions in 4x output."""
from pathlib import Path
import argparse
import hashlib
import csv

import cv2
import numpy as np

from experiments.trajectory.check import endpoints, rgba, variants


def frames(path):
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError(path)
    try:
        while True:
            ok, image = cap.read()
            if not ok:
                break
            h, w = image.shape[:2]
            scale = min(1, 1280/max(h,w))
            if scale < 1:
                image = cv2.resize(image, (round(w*scale),round(h*scale)), interpolation=cv2.INTER_AREA)
            yield cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    finally:
        cap.release()


def mae(a, b):
    return round(sum(cv2.mean(cv2.absdiff(a,b))[:3])/3, 4)


def measure(path, gpu, writer, index):
    seq = []
    for frame, im in enumerate(frames(path)):
        seq.append(im)
        if len(seq)!=5:
            continue
        start = frame-4
        a, b, out = endpoints(seq)
        rgba(gpu, a, b, 4, out)
        steps = [mae(x,y) for x,y in zip(seq,seq[1:])]
        for i, pred in enumerate(out, 1):
            truth = seq[i]
            rgb = cv2.cvtColor(pred, cv2.COLOR_RGBA2RGB)
            delta = cv2.absdiff(rgb, truth)
            tiles = cv2.resize(delta, (max(1,im.shape[1]//64),max(1,im.shape[0]//64)), interpolation=cv2.INTER_AREA)
            heat = tiles.mean(2)
            y,x = np.unravel_index(heat.argmax(), heat.shape)
            at = [int((x+.5)*im.shape[1]/heat.shape[1]), int((y+.5)*im.shape[0]/heat.shape[0])]
            mix = cv2.addWeighted(seq[0],1-i/4,seq[-1],i/4,0)
            writer.writerow([path.stem,start,i,*steps,mae(rgb,truth),mae(mix,truth),
                             mae(rgb,seq[0]),mae(rgb,seq[-1]),round(heat.max(),2),*at])
        seq = seq[-1:]
    index.writerow([path.stem, frame+1, im.shape[1],im.shape[0],hashlib.sha256(path.read_bytes()).hexdigest()])


def run(args):
    args.out.mkdir(exist_ok=True,parents=True)
    paths = sorted((args.clips/'extra').glob('*.mp4'))+sorted(args.clips.glob('*.mp4'))
    if args.names:
        paths = [p for p in paths if p.stem in args.names]
    with variants(args.engines,args.adapter,['base'],False) as gpus, (args.out/'metrics.csv').open('w',newline='') as f, (args.out/'clips.csv').open('w',newline='') as g:
        writer = csv.writer(f,lineterminator='\n')
        index = csv.writer(g,lineterminator='\n')
        writer.writerow('clip start slot step1 step2 step3 step4 mae blend from_a from_b peak x y'.split())
        index.writerow('clip frames width height sha256'.split())
        for path in paths:
            print(path.stem,flush=True)
            measure(path,gpus['base'],writer,index)
            f.flush()
            g.flush()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('clips','engines','out'):
        p.add_argument(arg,type=Path)
    p.add_argument('--names',nargs='+')
    p.add_argument('--adapter',type=int,default=1)
    cv2.setNumThreads(2)
    run(p.parse_args())
