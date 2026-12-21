"""Review actual transitions separately from the time-based sample."""
import csv
from contextlib import ExitStack
from pathlib import Path
import sys
import hashlib
import cv2
import numpy as np
from experiments.dynamic_ui.auto.natural import LEDGER, SCENES, SOURCES, variants, endpoints, rgba, mae

# Zero-based frame numbers. One midpoint for 2x, three slots for 4x.
EVENTS = [('football','clock',126),('football','player',195),
          ('wwe','left',398),('gow','meters',535)]


def run(root, folder, dest):
    paths = {tag:root/path for tag,path,_ in SOURCES}
    with LEDGER.open() as f:
        ledger = {row['id']:row for row in csv.DictReader(f)}
    with ExitStack() as stack:
        gpus={i:stack.enter_context(variants(folder,i,['base','trial'],False)) for i in (1,0)}
        w=csv.writer(stack.enter_context(dest.open('w',newline='')),lineterminator='\n')
        w.writerow('id roi start n card slot base_mae trial_mae changed'.split())
        for tag,roi,start in EVENTS:
            clip,areas=SCENES[tag]
            path=paths[tag]
            if hashlib.sha256(path.read_bytes()).hexdigest()!=ledger[clip]['sha256']:
                raise ValueError(path)
            cap=cv2.VideoCapture(str(path))
            cap.set(cv2.CAP_PROP_POS_FRAMES,start)
            seq=[]
            for i in range(5):
                ok,frame=cap.read()
                if not ok:
                    raise EOFError(start+i)
                frame=cv2.resize(frame[:2160],(1920,1080),interpolation=cv2.INTER_AREA)
                seq.append(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
            cap.release()
            x,y,right,bottom=[round(v*1920/512) for v in areas[roi]]
            r=np.s_[y:bottom,x:right]
            for n in [2,4]:
                a,b,p=endpoints(seq[:n+1])
                q=np.empty_like(p)
                views=[]
                for card,g in gpus.items():
                    rgba(g['base'],a,b,n,p)
                    rgba(g['trial'],a,b,n,q)
                    for i in range(1,n):
                        u,v=p[i-1][r][:,:,:3],q[i-1][r][:,:,:3]
                        w.writerow([clip,roi,start,n,card,i,mae(u,seq[i][r]),mae(v,seq[i][r]),
                                    np.any(u!=v,axis=2).sum()])
                        if card==1:
                            views.append(np.hstack([seq[i][r],u,v]))
                if not cv2.imwrite(str(folder/f'event-{roi}-{n}.png'),np.vstack(views)[:,:,::-1]):
                    raise OSError(folder)


if __name__=='__main__':
    cv2.setNumThreads(2)
    run(*map(Path,sys.argv[1:]))
