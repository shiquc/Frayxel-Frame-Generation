"""Time typical 1080p scenes as well as pairs that actually change."""
from experiments.coarse_recheck.probe import *
from experiments.stroke.timing import pairs
from experiments.side11.bench import rgba
from itertools import islice
from experiments.coarse_recheck.fresh import extra
from experiments.coarse_adapt.blind import PATHS

def inputs():
    yield from islice(pairs(TMP),4)
    for name,i,n,tag in [('v10035',107,4,'turn'),('s207921',68,2,'flash'),('w184403',374,4,'fast')]:
        v=cv.VideoCapture(str(PATHS[name]))
        try:
            for _ in range(i-n//2):assert v.grab()
            a=cv.cvtColor(v.read()[1],cv.COLOR_BGR2RGBA)
            for _ in range(n-1):assert v.grab()
            b=cv.cvtColor(v.read()[1],cv.COLOR_BGR2RGBA)
            yield tag,(a,b)
        finally:v.release()

def time(work,tag,names):
    out=work/tag
    out.mkdir()
    for card in [1,0]:
        with methods(work,card,names) as dev,(out/f'time-{card}.csv').open('x',newline='',buffering=1) as f:
            log=table(f,'case n card method iteration flow compose')
            for clip,(a,b) in inputs():
                assert a.shape==(1080,1920,4)
                for n in [2,4]:
                    pred={m:pair(g,a,b,n) for m,g in dev.items()}
                    buf=np.empty_like(pred['base'])
                    if clip in ('flash','turn','fast'):assert not np.array_equal(pred['base'],pred['guard'])
                    stats={m:[] for m in names}
                    for i in range(-9,27):
                        for j in range(len(names)):
                            m=names[(i+j)%len(names)]
                            x,y=rgba(dev[m],a,b,n,buf)
                            assert min(x,y)>0 and np.array_equal(buf,pred[m])
                            if i>=0:
                                log.writerow([clip,n,card,m,i,x,y])
                                stats[m].append(x+y)
                    print(card,clip,n,np.round([np.median(stats[m]) for m in names],4),flush=True)
            extra(out,card,dev)

if __name__=='__main__':time(Path(sys.argv[1]),sys.argv[2],['base','guard',*sys.argv[3:]])
