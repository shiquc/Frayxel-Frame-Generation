"""Real adjacent pairs, including final-grid and pixel stability checks."""
from experiments.grid_center.probe import *

def sample(g,a,b):
    x,cut=render(g,a,b,2)
    f=read_grid(g,a.shape,0)
    v,cf=render(g,shift(a,1,0),shift(b,1,0),2)
    assert cf==cut
    delta=peak(roi(x[0]),roi(v[0],1))
    return x[0],f,cut,count(mask(delta,8))

def run(out):
    with devices(out,1,['base','same','half','blend']) as dev,(out/'adjacent.csv').open('x',newline='') as file:
        log=table(file,'clip center group first cut method pixels base8 test8 changed8 cells changed_cells')
        for c,i,group,k,s in clips():
            if k==0:
                for n in (2,4):
                    a,b=s[2-n//2],s[2+n//2]
                    assert np.array_equal(pair(dev['base'],a,b,n),pair(dev['same'],a,b,n))
            for j in [1,2]:
                a,b=s[j:j+2]
                x,f,cut,b8=sample(dev['base'],a,b)
                for m in ('half','blend'):
                    y,g,cf,d8=sample(dev[m],a,b)
                    assert cf==cut
                    if cut:assert np.array_equal(x,y)
                    d=peak(roi(x),roi(y))
                    fd=np.max(np.abs(roi(f,margin=40)-roi(g,margin=40)),axis=2)
                    log.writerow([c,i,group,j,cut,m,d.size,b8,d8,count(mask(d,8)),fd.size,np.count_nonzero(fd)])

if __name__=='__main__':run(Path(sys.argv[1]))
