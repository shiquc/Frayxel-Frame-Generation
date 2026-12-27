"""Translate both inputs identically. Score the same interior scene pixels."""
import csv, sys
from pathlib import Path
from contextlib import ExitStack
import cv2 as cv
import numpy as np
from experiments.turn_scenes.run import frames, TMP, ROOT, read, table, CLIPS
from experiments.coarse_keep.run import pair, devices, flow_grid, gray

SOURCE=ROOT/'experiments/turn_scenes/results'
BUILD=TMP/'frayxel-local084'
DIRECTIONS=[(d,0) for d in (1,2,3,4,8,16,32)]+[(0,d) for d in (1,2,3,4)]
COLS='clip center group rank n slot card dx dy cut0 cut1 pixels delta_l1 diff8 diff32 bad0 bad1 hit8 hit32 fix harm sse0 sse1 edges edge8 edge_bad edge_hit'

def clips():
    picks=read(SOURCE/'picks.csv')
    for c in dict.fromkeys(r['clip'] for r in picks):
        pool=[r for r in picks if r['clip']==c]
        sel={int(pool[k]['center']):(pool[k]['group'],k) for k in (0,1,6,12,16,18)}
        for i,s in frames(c,sel):
            yield c,i,*sel[i],s

def shift(im,x,y,mode=cv.BORDER_REPLICATE):
    h,w=im.shape[:2]
    return cv.copyMakeBorder(im[:h-y,:w-x],y,0,x,0,mode)

def roi(im,x=0,y=0,margin=160):
    h,w=im.shape[:2]
    return im[margin+y:h-margin+y,margin+x:w-margin+x]

def peak(a,b):
    c=cv.split(cv.absdiff(a,b))
    return cv.max(c[0],cv.max(c[1],c[2]))

def mask(d,th):
    return cv.compare(d,th,cv.CMP_GT)

def count(a,b=None):
    return cv.countNonZero(a if b is None else cv.bitwise_and(a,b))

def edge(ref,a,b):
    e=cv.dilate(cv.Canny(gray(ref),60,140),np.ones((5,5),np.uint8))
    return cv.bitwise_and(e,mask(cv.absdiff(gray(a),gray(b)),24))

class Score:
    def __init__(self,ref,a,b,u,margin=160):
        self.ref=roi(ref,margin=margin)
        self.u=roi(u,margin=margin)
        self.e=roi(edge(ref,a,b),margin=margin)
        self.d=peak(self.u,self.ref)
        self.bad=mask(self.d,32)
        self.sse=round(cv.norm(self.u,self.ref,cv.NORM_L2SQR))
        self.margin=margin

    def measure(self,v,x,y):
        z=roi(v,x,y,self.margin)
        dc=peak(z,self.u)
        d=peak(z,self.ref)
        b=mask(d,32)
        p,q=mask(dc,8),mask(dc,32)
        return [d.size,round(cv.norm(z,self.u,cv.NORM_L1)),count(p),count(q),
                count(self.bad),count(b),count(self.bad,p),count(self.bad,q),
                count(self.bad,cv.bitwise_not(mask(d,16))),count(b,cv.bitwise_not(mask(self.d,16))),
                self.sse,round(cv.norm(z,self.ref,cv.NORM_L2SQR)),count(self.e),count(self.e,p),
                count(self.e,self.bad),count(self.e,cv.bitwise_and(self.bad,p))]

def render(g,a,b,n):
    out=pair(g,a,b,n)
    return out,int(flow_grid(g,a.shape,5)[0,0,0]>=16384)

def main(out):
    out.mkdir(exist_ok=True)
    import hashlib
    for row in read(SOURCE/'inputs.csv'):
        assert hashlib.sha256(CLIPS[row['clip']].read_bytes()).hexdigest()==row['sha256']
    with ExitStack() as stack:
        dev={k:stack.enter_context(devices(BUILD,k,['base']))['base'] for k in (1,0)}
        logs={}
        for mode in ['main','control']:
            f=stack.enter_context((out/(mode+'.csv')).open('x',newline='',buffering=1))
            logs[mode]=table(f,('kind ' if mode=='control' else '')+COLS)
        for c,i,group,k,s in clips():
            print(c,i,k,flush=True)
            for n in ([2,4] if k in (0,6,16) else [2]):
                a,b=s[2-n//2],s[2+n//2]
                for card,g in dev.items():
                    base,cut=render(g,a,b,n)
                    scores=[Score(s[3-n//2+j],a,b,u) for j,u in enumerate(base)]
                    for x,y in DIRECTIONS:
                        v,cut1=render(g,shift(a,x,y),shift(b,x,y),n)
                        for j,score in enumerate(scores):
                            logs['main'].writerow([c,i,group,k,n,j+1,card,x,y,cut,cut1,*score.measure(v[j],x,y)])
                    if n==2:
                        r,ct=render(g,a,b,2)
                        assert ct==cut and np.array_equal(base,r)
                        if k in (0,6,16):
                            for x,y in [(1,0),(4,0),(0,1),(32,0)]:
                                v,ct=render(g,shift(a,x,y,cv.BORDER_REFLECT_101),shift(b,x,y,cv.BORDER_REFLECT_101),n)
                                logs['control'].writerow(['reflect',c,i,group,k,2,1,card,x,y,cut,ct,*scores[0].measure(v[0],x,y)])
                            u,cu=render(g,a,a,2)
                            v,cv1=render(g,shift(a,1,0),shift(a,1,0),2)
                            assert np.array_equal(u[0],a) and np.array_equal(v[0],shift(a,1,0))
                            logs['control'].writerow(['still',c,i,group,k,2,1,card,1,0,cu,cv1,*Score(a,a,a,u[0]).measure(v[0],1,0)])

if __name__=='__main__':
    main(Path(sys.argv[1]))
