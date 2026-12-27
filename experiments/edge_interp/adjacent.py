"""Adjacent-frame stability only, with unmodified shader controls."""
from experiments.edge_interp.probe import *

def run(out):
    with methods(out,1,['base','same','agree_both']) as dev,(out/'adjacent.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'clip center group first cut pixels base8 test8 changed8')
        for c,i,group,k,s in clips():
            if not k:
                for n in (2,4):
                    a,b=s[2-n//2],s[2+n//2]
                    assert np.array_equal(pair(dev['base'],a,b,n),pair(dev['same'],a,b,n))
            for j in [1,2]:
                a,b=s[j:j+2]
                x,y=shift(a,1,0),shift(b,1,0)
                D=[]
                for m in ('base','agree_both'):
                    z,cut=render(dev[m],a,b,2)
                    v,cf=render(dev[m],x,y,2)
                    assert cf==cut
                    if m=='base':base=z[0]
                    elif cut:assert np.array_equal(base,z[0])
                    d=peak(roi(z[0]),roi(v[0],1))
                    D.append(count(mask(d,8)))
                log.writerow([c,i,group,j,cut,d.size,*D,count(mask(peak(roi(base),roi(z[0])),8))])

if __name__=='__main__':run(Path(sys.argv[1]))
