"""Natural HUD regression on fixed time samples. No overlays or UI input."""
import csv
from contextlib import ExitStack
import hashlib
from pathlib import Path
import sys

import cv2
import numpy as np

from experiments.bursts.scan import endpoints, rgba, variants, mae
from experiments.history.evaluate import SOURCES
from experiments.game_library.seen import lookup

LEDGER = Path(__file__).parents[2]/'game_library/tested.csv'
# Coordinates measured on a 512 x 288 preview of each recording.
SCENES = {
    'football': ('14', {'clock':(116,18,152,34),'player':(25,257,117,274),
                        'radar':(219,230,293,277)}),
    'wwe': ('7', {'left':(28,250,97,275),'right':(409,250,481,275)}),
    'gow': ('17', {'meters':(64,243,158,263)}),
    'stranger': ('2', {'status':(21,243,124,266),'prompt':(157,204,355,224)}),
    'skyrim': ('19', {'compass':(182,9,329,28)}),
    'hunter': ('3', {'quest':(412,28,505,49),'map':(5,203,85,281)}),
}


def starts(row):
    if row.get('natural_ui4_starts'):
        return list(map(int,row['natural_ui4_starts'].split()))
    picks = []
    for first in range(7,600,24):
        for s in range(first,first+15):
            if lookup(row,s-1,s+5)=='KNOWN_CLIP_UNCONFIRMED_RANGE':
                picks.append(s)
                break
    return picks


def windows(path, picks):
    cap=cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError(path)
    try:
        frame=0
        for start in picks:
            while frame<start:
                if not cap.grab():
                    raise EOFError(frame)
                frame+=1
            seq=[]
            for _ in range(5):
                ok,im=cap.read()
                if not ok:
                    raise EOFError(frame)
                frame+=1
                im=im[:im.shape[1]*9//16]
                if im.shape[1]>1920:
                    im=cv2.resize(im,(1920,1080),interpolation=cv2.INTER_AREA)
                seq.append(cv2.cvtColor(im,cv2.COLOR_BGR2RGB))
            yield start,seq
    finally:
        cap.release()


def run(root, folder, dest):
    paths={tag:root/path for tag,path,_ in SOURCES}
    with LEDGER.open() as f:
        ledger={r['id']:r for r in csv.DictReader(f)}
    with ExitStack() as stack:
        devices={i:stack.enter_context(variants(folder,i,['base','trial'],False)) for i in (1,0)}
        out=stack.enter_context(dest.open('w',newline=''))
        w=csv.writer(out,lineterminator='\n')
        w.writerow('id start slot card roi pixels changed improved worse ab_mae base_mae trial_mae'.split())
        for tag,(clip,areas) in SCENES.items():
            path=paths[tag]
            row=ledger[clip]
            if hashlib.sha256(path.read_bytes()).hexdigest()!=row['sha256']:
                raise ValueError(path)
            for start,seq in windows(path,starts(row)):
                a,b,p=endpoints(seq)
                q=np.empty_like(p)
                for card,engines in devices.items():
                    rgba(engines['base'],a,b,4,p)
                    rgba(engines['trial'],a,b,4,q)
                    for label,box in areas.items():
                        x,y,right,bottom=[round(v*1920/512) for v in box]
                        r=np.s_[y:bottom,x:right]
                        ab=mae(seq[0][r],seq[4][r])
                        view=[]
                        for i,ref in enumerate(seq[1:4],1):
                            u,v=p[i-1][r][:,:,:3],q[i-1][r][:,:,:3]
                            e,f=[cv2.absdiff(z,ref[r]).sum(axis=2) for z in (u,v)]
                            w.writerow([clip,start,i,card,label,e.size,np.any(u!=v,axis=2).sum(),
                                        (e>f).sum(),(e<f).sum(),ab,mae(u,ref[r]),mae(v,ref[r])])
                            if card==1:
                                view.append(np.hstack([seq[0][r],ref[r],u,v,seq[4][r]]))
                        if view:
                            target=folder/f'{tag}-{label}-{start}.png'
                            if not cv2.imwrite(str(target),np.vstack(view)[:,:,::-1]):
                                raise OSError(target)
            print(tag,flush=True)
            out.flush()


if __name__=='__main__':
    cv2.setNumThreads(2)
    run(*map(Path,sys.argv[1:]))
