"""Interleaved A/B timings on identical 1080p inputs."""
from experiments.edge_interp.probe import *
from experiments.stroke.timing import pairs
from itertools import islice

def measure(out,run,names,rounds=24):
    for card in [1,0]:
        with methods(out,card,names) as dev,(out/f'{run}-{card}.csv').open('x',newline='') as f:
            log=table(f,'case n card method iteration flow compose')
            print(dev['base'].adapter,flush=True)
            for tag,(a,b) in islice(pairs(TMP),4):
                for n in [2,4]:
                    pred={m:pair(g,a,b,n) for m,g in dev.items()}
                    buf=np.empty_like(pred['base'])
                    stats={m:[] for m in names}
                    for i in range(-8,rounds):
                        for j in range(len(names)):
                            m=names[(i+j)%len(names)]
                            x,y=rgba(dev[m],a,b,n,buf)
                            assert min(x,y)>0 and np.array_equal(buf,pred[m])
                            if i>=0:
                                log.writerow([tag,n,card,m,i,x,y])
                                stats[m].append(x+y)
                    f.flush()
                    print(tag,n,np.round([np.median(stats[m]) for m in names],4),flush=True)

if __name__=='__main__':measure(Path(sys.argv[1]),sys.argv[2],['base']+sys.argv[3:])
