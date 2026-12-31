"""Controlled foreground on real game triplets. This is a hybrid test, not real recorded fences."""
import csv
import sys
import cv2
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench import Probe,cases,out


def rail(seq,pitch,speed,coverage,axis):
    h,w=seq.shape[1:3]
    a,b=(w,h) if not axis else (h,w)
    u=np.arange(a,dtype=np.float32)[None,:]
    v=np.arange(b,dtype=np.float32)[:,None]
    rows=(abs(v-b*.5)<b*coverage/2)
    frames=[]
    for t,img in zip((-.5,0,.5),seq):
        p=u+.012*v-t*speed
        k=np.round(p/pitch)
        dist=abs(p-k*pitch-.11*pitch*np.sin(1.78*k))
        alpha=np.clip(.12*pitch+.5-dist,0,1)*rows
        color=155+50*np.cos(2.3*k)+15*np.sin(.03*v)
        if axis:
            alpha,color=alpha.T,color.T
        frames.append((img*(1-alpha[...,None])+(alpha*color)[...,None]).astype('uint8'))
        if t==0:
            mask=(dist<.12*pitch+1.5)&rows&(u>24)&(u<a-24)
            if axis:
                mask=mask.T
    return frames,mask


def run(card):
    with Probe(card) as p,(out/f'overlay-{card}.csv').open('w',newline='') as file:
        writer=csv.writer(file)
        writer.writerow('name,n,mode,mae,region,gate,fast5,fast9,fast14,dx,cx,xx,xy,dy,cy,yx,yy'.split(','))
        for i,(name,seq,_) in enumerate(cases('real')):
            if i%3:
                continue
            j=i//3
            for cov in (20,50,85):
                pitch=(8,13,21)[j%3]
                speed=(7.5,15.5)[(j//3)%2]
                axis=(j//6)%2
                f,mask=rail(seq,pitch,speed,cov/100,axis)
                for m in (0,2,7,8):
                    p.mode(f[0].shape,m)
                    result=p.interpolate_batch(f[0],f[-1],2)[0]
                    info=p.diag()
                    err=cv2.absdiff(result,f[1])
                    writer.writerow([f'{cov}_{pitch}_{speed}_{axis}_{name}',2,m,
                                     np.mean(cv2.mean(err)[:3]),err[mask].mean(),*info])
            file.flush()
            print(i,name,flush=True)


if __name__=='__main__':
    run(int(sys.argv[1]))
