"""Locate the biggest local disagreement per clip without treating it as an improvement."""
from experiments.turn_scenes.run import *

def pairs(out):
    rows=read(out/'adjacent.csv')
    with devices(TMP/'frayxel-local084',1,['base','flat']) as dev:
        for c in dict.fromkeys(r['clip'] for r in rows):
            r=max((r for r in rows if r['clip']==c),key=lambda x:int(x['over8']))
            if int(r['over8'])==0:continue
            i=int(r['first'])
            j,seq=next(frames(c,[max(i,2)]))
            a,b=seq[2+i-j:4+i-j]
            x,y=[old.pair(g,a,b,2)[0] for g in dev.values()]
            d=cv.absdiff(x,y)[:,:,:3]
            assert (d.max(axis=2)>8).sum()==int(r['over8'])
            v=cv.boxFilter(d.sum(axis=2).astype('f'),-1,(240,152),normalize=False)[76:-76,120:-120]
            top,left=map(int,np.unravel_index(v.argmax(),v.shape))
            print(c,i,left,top,flush=True)
            old.compare(out,'adj-'+c,[a,x,y,b],(left,top,240,152))

if __name__=='__main__':pairs(Path(sys.argv[1]))
