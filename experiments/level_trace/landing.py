"""Where did L0 changes land? The middle frame is reserved for evaluation."""
import sys
from pathlib import Path
import numpy as np
import cv2 as cv
from experiments.level_trace.run import bind, devices, table, pair, labels_for, games, synthetic, peak

def evaluate(g,config,work,out,row,log):
    c,i,group,k,n,a,r,b,_=row
    name=f'{c}_{i}_{k}_{n}'
    f=work/('synth' if group=='known' else 'game')/(name+'.npz')
    if not f.exists():return
    with np.load(f) as data:
        pts=data['pts']
        sel,state=data['sel0'],data['state0']
    h,w=a.shape[:2]
    goal,_,_=labels_for(pts,0,((h+3)//4,(w+3)//4,4))
    config()
    base=pair(g,a,b,2)[0]
    for mode in (1,2):
        z=np.unique(sel[state==mode]//2)
        if not len(z):continue
        config(0,mode,goal)
        v=pair(g,a,b,2)[0]
        mask=np.zeros((h,w),np.uint8)
        if group=='known':
            x=(420 if c=='thin' else 180)*2+4*k
            mask[140:580,x:x+(16 if c=='thin' else 240)]=1
        else:
            x,y=np.rint(pts[z].mean(axis=1)).astype(np.int32).T
            mask[y,x]=1
            mask=cv.dilate(mask,np.ones((9,9),np.uint8))
        err0,err1=peak(r,base),peak(r,v)
        diff=peak(base,v)
        for tag,roi in [('target',mask==1),('outside',mask==0)]:
            ix=roi&(diff>0)
            log.writerow([c,i,group,k,n,mode,tag,len(z),roi.sum(),ix.sum(),(roi&(diff>8)).sum(),
                          round(cv.norm(base,r,cv.NORM_L2SQR,roi.astype(np.uint8))),
                          round(cv.norm(v,r,cv.NORM_L2SQR,roi.astype(np.uint8))),
                          (roi&(err0>32)&(err1<=16)).sum(),(roi&(err0<=16)&(err1>32)).sum()])
        if group!='motion' or not (diff>8).any():continue
        def cost(u):
            return ((u[:,:,:3].astype(np.float32)-r[:,:,:3])**2).sum(2)
        gain=cv.boxFilter(cost(base)-cost(v),-1,(128,96),normalize=False,borderType=cv.BORDER_CONSTANT)
        for sign,tag in [(1,'fix'),(-1,'harm')]:
            y,x=np.unravel_index((gain*sign).argmax(),gain.shape)
            val=int(gain[y,x]*sign)
            if val<50000:continue
            y,x=int(np.clip(y,90,h-90)),int(np.clip(x,144,w-144))
            cut=np.hstack([im[y-90:y+90,x-144:x+144] for im in (r,base,v)])
            cv.imwrite(str(out/f'{tag}_{val:010d}_{name}_{mode}_{x}_{y}.png'),cv.cvtColor(cut,cv.COLOR_RGBA2BGR))

def main(work):
    out=work/'landing'
    out.mkdir()
    with devices(work,1,['base']) as dev,(out/'regions.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'clip center group rank gap mode region tracks pixels changed diff8 sse0 sse fix harm')
        g=dev['base']
        config=bind(g,work)
        for source in [synthetic,games]:
            for row in source():
                evaluate(g,config,work,out,row,log)

if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
