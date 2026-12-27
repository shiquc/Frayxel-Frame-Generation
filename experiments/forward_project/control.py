"""Ensure building and binding the landing map alone leaves the baseline untouched."""
from experiments.forward_project.run import *
from experiments.grid_shift.run import table

def main(out):
    with (out/'control.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'card clip center n outputs mismatch')
        for card in (1,0):
            with methods(out,card,['base','same']) as dev:
                for c,i,_,s in bench.cases('grid'):
                    n=len(s)-1
                    a,b=s[0],s[-1]
                    u,v=(pair(g,a,b,n) for g in dev.values())
                    log.writerow([card,c,i,n,len(u),np.count_nonzero(u!=v)])
                    assert np.array_equal(u,v)
if __name__=='__main__':main(Path(sys.argv[1]))
