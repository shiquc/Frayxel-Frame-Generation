"""Match real frames independently of both GPU outputs, then inspect the GPU samples there."""
from experiments.phase_trace.probe import *

def length(x):
    return np.linalg.norm(x,axis=-1)

def features(s):
    sift=cv.SIFT_create(nfeatures=3600,contrastThreshold=.022)
    matcher=cv.BFMatcher()
    def extract(x):
        points,d=sift.detectAndCompute(cv.cvtColor(x,cv.COLOR_RGBA2GRAY),None)
        return np.array([p.pt for p in points],np.float32),d
    def match(a,b):
        return {m.queryIdx:m.trainIdx for m,n in matcher.knnMatch(a,b,k=2) if m.distance<.75*n.distance}
    p,a=extract(s[0])
    tracks=[p]
    keep=np.ones(len(p),bool)
    for x in s[1:]:
        q,b=extract(x)
        ab=match(a,b)
        ba=match(b,a)
        matched=np.full_like(p,np.nan)
        for i,j in ab.items():
            if ba.get(j)==i:matched[i]=q[j]
        tracks.append(matched)
        keep &= np.isfinite(matched[:,0])
    v=np.stack(tracks,axis=1)[keep]
    if not len(v):return v
    # Collapse multiple keypoint orientations at a location. Reject stationary details.
    v=v[np.unique(np.rint(v[:,0]),axis=0,return_index=True)[1]]
    d=v[:,4]-v[:,0]
    good=length(d)>=16
    v,d=v[good],d[good]
    h,w=s[0].shape[:2]
    good=((v>=3)&(v<np.array([w-3,h-3]))).all((1,2))
    return v[good]

_cache={}
def sample(out,k,m,side,s,u):
    if k not in _cache:_cache[k]=features(s)
    v=_cache[k]
    if k==FOCUS:
        for i,x in enumerate(u,1):
            np.save(out/f'{m}_{side}_{i}.npy',decode(x[380:540,835:1091]))
    path=out/('points_'+'_'.join(k)+'.csv')
    with path.open('a',newline='') as file:
        import csv
        log=csv.writer(file,lineterminator='\n')
        if file.tell()==0:log.writerow('method side point slot ax ay bx by x y sx sy'.split())
        for i,x in enumerate(u,1):
            xy=np.rint(v[:,i]).astype(int)
            if not len(xy):continue
            delta=decode(x[xy[:,1],xy[:,0]][:,None])[:,0]
            for j,(t,pt) in enumerate(zip(v,xy+delta)):
                log.writerow([m,side,j,i,*t[0],*t[4],*t[i],*pt])
