import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
from itertools import islice
import zlib,time
def bench():
    sources=list(islice(pairs(T),4))
    for p,r,m in library.clips():
        if r['id']=='5':
            v=next(library.read(p,m,[164]))[1]
            sources.append(('mario164',(v[0],v[4])))
            break
    assert len(sources)==5
    with (D/'tail.csv').open('x',newline='',buffering=1) as f:
        log=csv.writer(f)
        log.writerow('card case height n run round first version flow fusion total'.split())
        for card in [0]:
            with devices(card,['base','valid'],True) as dev:
                assert dev['base'].lib._handle!=dev['valid'].lib._handle
                print(card,dev['base'].adapter,flush=True)
                jobs=[(tag,a,b,n) for tag,(a,b) in sources[-1:] for n in (6,)]
                for run in range(6):
                    for tag,a,b,n in (jobs if run%2==0 else reversed(jobs)):
                        expect={k:zlib.crc32(render(g,a,b,n)) for k,g in dev.items()}
                        buf=np.empty((n-1,*a.shape),np.uint8)
                        totals={k:[] for k in dev}
                        for i in range(-16,100):
                            order=('base','valid') if (i+run)%2==0 else ('valid','base')
                            for k in order:
                                t,u=rgba(dev[k],a,b,n,buf)
                                assert zlib.crc32(buf)==expect[k]
                                assert t>0 and u>0
                                if i>=0:
                                    totals[k].append(t+u)
                                    log.writerow([card,tag,len(a),n,run,i,order[0],k,t,u,t+u])
                        print(card,tag,n,run,np.round([np.median(x) for x in totals.values()],4),flush=True)
if __name__=='__main__':bench()
