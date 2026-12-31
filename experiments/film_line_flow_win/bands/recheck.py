"""Repeat the worst synthetic cases on both adapters, reversing the evaluation order."""
import sys
import csv
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test import Bands, scene, cv2, np, out, performance

if not performance:
    raise ValueError('Use --performance')
with (out/'repeat.csv').open('w',newline='') as log:
    w=csv.writer(log)
    w.writerow(['card','case','mode','mae','region','outside','global','bands'])
    for card in (1,0):
        with Bands(card) as p:
            for pitch,speed,axis in ((7,-17.25,0),(8,26.5,1)):
                seed=int((777000+pitch*1000+speed*20+axis) if pitch==7 else (pitch*1000+speed*10+axis))
                seq,mask=scene('depth',pitch,speed,axis,seed)
                results={}
                scores={}
                for mode in (128,0,0,128,0,128):
                    p.mode(seq[0],mode)
                    rgb=p.interpolate_batch(seq[0],seq[2],2)[0]
                    if mode in results and not np.array_equal(rgb,results[mode]):
                        raise ValueError('Non-repeatable output')
                    results[mode]=rgb
                    err=cv2.absdiff(rgb,seq[1])
                    scores[mode]=float(err.mean())
                    w.writerow([card,f'depth_{pitch}_{speed}_{axis}',mode,scores[mode],err[mask].mean(),
                                err[~mask].mean(),*p.diag()])
                print(card,pitch,scores,100*(scores[128]/scores[0]-1))
