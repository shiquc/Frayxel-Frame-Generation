"""Registered game windows, identical reference pixels for all methods."""
from experiments.texture_pyramid.probe import *
from experiments.contour.games import sequences
from experiments.pan_luma.real import edge
from itertools import islice

def metrics(s,u,masks):
    prior=None
    for j,(r,v,mask) in enumerate(zip(s[1:-1],u,masks),1):
        diff=cv.subtract(v,r,dtype=cv.CV_16S)
        l1=round(cv.norm(diff,cv.NORM_L1))
        temporal=l1 if prior is None else round(cv.norm(diff,prior,cv.NORM_L1))
        if j==len(u):temporal+=l1
        prior=diff
        err=peak(v,r)
        yield [round(cv.norm(diff,cv.NORM_L2SQR)),l1,round(cv.norm(diff,cv.NORM_L1,mask)),
               temporal,cv.countNonZero(cv.compare(err,32,cv.CMP_GT))]

def consider(folder,best,clip,start,n,method,s,base,u,rows,ref):
    for i,(a,b) in enumerate(zip(rows,ref),1):
        gain=b[0]-a[0]
        label='win' if gain>0 else 'loss'
        key=clip,method,label
        if abs(gain)<=best.get(key,0):continue
        best[key]=abs(gain)
        r=s[i]
        diff=peak(base[i-1],r).astype(np.float32)-peak(u[i-1],r)
        if gain<0:diff=-diff
        _,_,_,(x,y)=cv.minMaxLoc(cv.boxFilter(diff,-1,(96,64)))
        x=max(0,min(x-160,r.shape[1]-320))
        y=max(0,min(y-96,r.shape[0]-192))
        strip=np.hstack([im[y:y+192,x:x+320] for im in (r,base[i-1],u[i-1])])
        path=folder/f'{clip}_{method}_{label}_{start}_{n}_{i}_{x}_{y}.png'
        assert cv.imwrite(str(path),cv.cvtColor(strip,cv.COLOR_RGBA2BGR))

def games(work,dev):
    folder=work/'examples'
    folder.mkdir()
    best={}
    with (work/'games.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'clip start n slot card method sse l1 edge temporal bad')
        for row in load(HERE.parent/'showcase080/results','sources'):
            c=row['id']
            print('clip',c,flush=True)
            for start,seq in sequences(row):
                bands=[edge(r) for r in seq[1:4]]
                for n in (2,4):
                    s=seq[:n+1]
                    for card,gpus in dev.items():
                        for m,g in gpus.items():
                            u=pair(g,s[0],s[-1],n)
                            if m!='base' and np.array_equal(u,base):rows=ref
                            else:rows=list(metrics(s,u,bands))
                            if m=='base':
                                base=u
                                ref=rows
                            elif card==1:
                                consider(folder,best,c,start,n,m,s,base,u,rows,ref)
                            for j,r in enumerate(rows,1):log.writerow([c,start,n,j,card,m,*r])

def timing(work,dev,names=NAMES):
    with (work/'timing.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'clip n card method iteration flow compose')
        for card,gpus in dev.items():
            for c,(a,b) in islice(pairs(TMP),4):
                print(card,c,flush=True)
                for n in (2,4):
                    ref={m:pair(g,a,b,n) for m,g in gpus.items()}
                    buf=np.empty_like(ref['base'])
                    for i in range(-8,28):
                        for j in range(len(names)):
                            m=names[(i+j)%len(names)]
                            x,y=rgba(gpus[m],a,b,n,buf)
                            assert min(x,y)>0 and np.array_equal(buf,ref[m])
                            if i>=0:log.writerow([c,n,card,m,i,x,y])

if __name__=='__main__':
    work=Path(sys.argv[1])
    with ExitStack() as stack:
        dev={c:stack.enter_context(methods(work,c,NAMES)) for c in [1,0]}
        for job in sys.argv[2:]:{'games':games,'timing':timing}[job](work,dev)
