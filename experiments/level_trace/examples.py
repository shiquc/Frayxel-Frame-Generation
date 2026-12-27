"""Find a 128 x 96 neighborhood of greatest local gain or loss for the two extreme L5 cases."""
from pathlib import Path
import sys
import cv2 as cv
import numpy as np
from experiments.grid_shift.run import frames, read, table
from experiments.level_trace.run import devices, bind, pair, labels_for

def main(work):
    rows=[r for r in read(work/'game/scores.csv') if r['mode']=='2' and r['level']=='5' and r['group']=='motion']
    rows.sort(key=lambda r:int(r['sse'])-int(r['sse0']))
    out=work/'examples'
    out.mkdir()
    with devices(work,1,['base']) as dev,(out/'boxes.csv').open('x',newline='') as f:
        g=dev['base']
        set_level=bind(g,work)
        log=table(f,'tag clip center gap x y width height')
        for row,sign,tag in [(rows[0],1,'better'),(rows[-1],-1,'worse')]:
            c,i,k,n=row['clip'],int(row['center']),int(row['rank']),int(row['gap'])
            pts=np.load(work/'game'/f'{c}_{i}_{k}_{n}.npz')['pts']
            _,s=next(frames(c,[i]))
            a,r,b=s[2-n//2],s[2],s[2+n//2]
            h,w=a.shape[:2]
            goal,_,_=labels_for(pts,5,((h+127)//128,(w+127)//128,4))
            set_level()
            u=pair(g,a,b,2)[0]
            set_level(5,2,goal)
            v=pair(g,a,b,2)[0]
            def cost(im):
                return ((im[:,:,:3].astype(np.float32)-r[:,:,:3])**2).sum(2)
            assert round(cv.norm(v,r,cv.NORM_L2SQR))==int(row['sse'])
            score=cv.boxFilter(cost(u)-cost(v),-1,(128,96),normalize=False,borderType=cv.BORDER_CONSTANT)
            y,x=np.unravel_index((score*sign).argmax(),score.shape)
            y,x=int(np.clip(y,110,h-110)),int(np.clip(x,168,w-168))
            imgs=[cv.cvtColor(im,cv.COLOR_RGBA2BGR) for im in (r,u,v)]
            crop=np.hstack([im[y-110:y+110,x-168:x+168] for im in imgs])
            log.writerow([tag,c,i,n,x-168,y-110,336,220])
            cv.imwrite(str(out/(tag+'.png')),crop)
            cv.imwrite(str(out/(tag+'_full.png')),np.hstack(imgs))
if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
