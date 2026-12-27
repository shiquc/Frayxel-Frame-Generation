"""Repeat without any synthesized border. Extract shifted windows from real overscan."""
from experiments.grid_shift.run import *

def run(out):
    with devices(BUILD,1,['base']) as dev,(out/'window.csv').open('x',newline='') as f:
        log=table(f,COLS)
        for c,i,group,k,s in clips():
            if group!='motion':continue
            a,ref,b=s[1:4]
            def view(img,x=0,y=0):
                return np.ascontiguousarray(img[8-y:-8-y,8-x:-8-x])
            u,cut=render(dev['base'],view(a),view(b),2)
            score=Score(view(ref),view(a),view(b),u[0])
            for x,y in [(1,0),(4,0),(-1,0),(0,1),(0,-1)]:
                v,ct=render(dev['base'],view(a,x,y),view(b,x,y),2)
                assert np.array_equal(roi(view(a,x,y),x,y),roi(view(a)))
                log.writerow([c,i,group,k,2,1,1,x,y,cut,ct,*score.measure(v[0],x,y)])
if __name__=='__main__':run(Path(sys.argv[1]))
