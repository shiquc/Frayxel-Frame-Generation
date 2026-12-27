"""Offline timing check, never used to choose a phase."""
from pathlib import Path
import sys
from experiments.turn_accel.probe import np,cv,gray,wall,table,ROOT
from experiments.history.evaluate import clips
from experiments.turn_accel.more import rgba

def match(a,b):
    d=cv.BFMatcher().knnMatch(a[1],b[1],k=2)
    return {x.queryIdx:x.trainIdx for x,y in d if x.distance<0.72*y.distance}

def track(seq):
    sift=cv.SIFT_create(nfeatures=2800,contrastThreshold=0.015)
    k=[sift.detectAndCompute(gray(x)[140:780],None) for x in (seq[0],seq[len(seq)//2],seq[-1])]
    am,mb,ba=[match(k[i],k[(i+1)%3]) for i in range(3)]
    xyz=[(i,j,mb[j]) for i,j in am.items() if ba.get(mb.get(j))==i]
    points=np.array([[k[t][0][p].pt for t,p in enumerate(r)] for r in xyz],np.float32)
    x=points[:,:,0]
    dx=x[:,2]-x[:,0]
    mask=(np.abs(dx)>35)&(x[:,1]>380)&(x[:,1]<1540)
    ratio=(x[mask,1]-x[mask,0])/dx[mask]
    return [len(ratio),*np.round(np.percentile(ratio,[25,50,75]),4),round(float(np.median(dx[mask])),1)]

def check(work):
    with (work/'track.csv').open('x',newline='') as f:
        w=table(f,'case n matches q25 median q75 dx')
        for i,n,_,seq in wall([354,524,525,813]):
            w.writerow([i,n,*track(seq)])
        for tag,prev,seq in clips(ROOT.parent/'.test-tmp',[4],1920,'all'):
            if tag=='skyrim/304':
                w.writerow([tag,4,*track([rgba(x) for x in seq])])
                break

if __name__=='__main__':check(Path(sys.argv[1]))
