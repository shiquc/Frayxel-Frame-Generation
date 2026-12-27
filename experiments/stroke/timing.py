"""Interleave embedded SDK and experiments. Time only flow plus composition."""
import csv
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.side11.bench import variants, rgba


def pairs(root):
    for tag in ('hunter','gow','wwe','stranger'):
        pair = np.fromfile(root/'frayxel-ui-flicker-075'/(tag+'.rgba'),np.uint8)
        yield tag, pair.reshape(2,1080,1920,4)
    for tag, start in [('lumberjack_starter',308),('pvp_combat',4091)]:
        v = cv2.VideoCapture(str(root/'frayxel-minecraft-081'/(tag+'.mp4')))
        v.set(1,start)
        frames = [cv2.cvtColor(v.read()[1],cv2.COLOR_BGR2RGBA) for _ in range(3)]
        v.release()
        yield tag[:3], (frames[0],frames[-1])


def run(work, dest, rounds, names):
    dest.mkdir(exist_ok=True,parents=True)
    for card in (1,0):
        with variants(work,card,names,False) as g, (dest/f'time-{card}.csv').open('w',newline='') as f:
            print(g['base'].adapter,flush=True)
            log = csv.writer(f,lineterminator='\n')
            log.writerow('case n round method flow fusion'.split())
            for tag,(a,b) in pairs(work.parent):
                for n in (2,4):
                    out = np.empty((n-1,*a.shape),np.uint8)
                    times = {m:[] for m in names}
                    for i in range(-6,rounds):
                        for j in range(len(names)):
                            m = names[(i+j)%len(names)]
                            x,y = rgba(g[m],a,b,n,out)
                            if i >= 0:
                                assert min(x,y)>0
                                log.writerow([tag,n,i,m,x,y])
                                times[m].append(x+y)
                    f.flush()
                    med = [np.median(t) for t in times.values()]
                    print(tag,n,round(float(med[0]),3),np.round(100*np.array(med[1:])/med[0]-100,2),flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]),['base',*sys.argv[4:]])
