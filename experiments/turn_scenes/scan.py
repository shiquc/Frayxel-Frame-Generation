"""Rank by motion of original footage only. No generated frames in selection."""
from pathlib import Path
import sys,csv,hashlib
import numpy as np
import cv2 as cv
from experiments.coarse_keep.run import ROOT, table
from experiments.game_library.seen import lookup
from experiments.coarse_keep.summary import read

TMP=ROOT.parent/'.test-tmp'
RAW=ROOT/'runs/showcase_dev5'
CLIPS={name:RAW/('top10'+d)/(name+'.h264') for d,names in [
    ('a','v10035 v43214'),('g','p131371 p171636 s207921'),
    ('f','c209793 f126878 w184403')] for name in names.split()}
CLIPS.update(mcp=TMP/'frayxel-minecraft-081/pvp_combat.mp4',mcl=TMP/'frayxel-minecraft-081/lumberjack_starter.mp4',jin=RAW/'top10b/jin720.mp4')

def rank(a,b):
    p=np.mgrid[19:155:14,22:302:16].reshape(2,-1)[::-1].T.copy().astype(np.float32)
    q,ok,err=cv.calcOpticalFlowPyrLK(a,b,p,None,winSize=(17,17),maxLevel=3)
    d=(q-p)[(ok.ravel()>0)&(err.ravel()<20)]
    if len(d)<12:return 0,0,0,0
    x,y=np.median(d,axis=0)
    support=np.count_nonzero(np.linalg.norm(d-[x,y],axis=1)<max(2,abs(x)*.32))/len(p)
    return round(float(x),3),round(float(y),3),round(support,3),round(max(0.,float(abs(x)-abs(y)*.6))*support,4)

def scan(out,names):
    out.mkdir(exist_ok=True)
    with (ROOT/'experiments/game_library/tested.csv').open(encoding='utf-8-sig') as fp:
        seen={r['sha256']:r for r in csv.DictReader(fp)}
    with (out/'scan.csv').open('x',newline='',buffering=1) as f,(out/'sources.csv').open('x',newline='',buffering=1) as h:
        log=table(f,'clip center dx dy support score')
        source=table(h,'clip id sha256 width height fps frames observed')
        for name,path in CLIPS.items():
            if names and name not in names:continue
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            row=seen.get(digest)
            v=cv.VideoCapture(str(path))
            assert v.isOpened(),path
            w,height,fps,frames=[v.get(i) for i in [3,4,5,7]]
            print(name,int(w),int(height),round(fps,2),row['id'] if row else 'new',flush=True)
            seq=[]
            count=14000 if name=='jin' else 0
            if count:assert v.set(cv.CAP_PROP_POS_FRAMES,count)
            peak=0
            shots=[]
            while count<({'jin':16600,'mcp':3600,'mcl':3000}.get(name,2200)):
                if not v.grab():break
                if count%2==0:
                    ok,pic=v.retrieve()
                    assert ok
                    small=cv.resize(pic,(320,180),interpolation=cv.INTER_LINEAR)
                    seq=(seq+[cv.cvtColor(small,cv.COLOR_BGR2GRAY)])[-3:]
                    if len(seq)==3 and (name!='v43214' or count>=176):
                        r=rank(seq[0],seq[-1])
                        if row is None or lookup(row,count-4,count)=='KNOWN_CLIP_UNCONFIRMED_RANGE':
                            log.writerow([name,count-2,*r])
                            if r[-1]>peak:peak=r[-1];best=small.copy()
                    if count in (24,148,252):shots.append(small)
                count+=1
            v.release()
            source.writerow([name,row['id'] if row else 'new',digest,int(w),int(height),round(fps,3),int(frames) if frames>0 else count,count])
            if peak:shots.append(best)
            if shots:cv.imwrite(str(out/(name+'.png')),np.hstack(shots))
            print(name,count,peak,flush=True)

if __name__=='__main__':scan(Path(sys.argv[1]),sys.argv[2:])
