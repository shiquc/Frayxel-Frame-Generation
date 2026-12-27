"""Adjacent inputs as a separate change-only check. There is no known midpoint."""
from experiments.turn_scenes.run import *
from experiments.coarse_keep.archive import save

def evaluate(out):
    picks=read(out/'picks.csv')
    with devices(TMP/'frayxel-local084',1,['base','flat']) as dev,(out/'adjacent.csv').open('x',newline='',buffering=1) as f:
        w=table(f,'clip first width height changed mean_delta over8')
        for name in dict.fromkeys(r['clip'] for r in picks):
            print(name,flush=True)
            centers={int(r['center']) for r in picks if r['clip']==name}
            for i,seq in frames(name,centers):
                for start in [1,2]:
                    a,b=seq[start:start+2]
                    x,y=[old.pair(g,a,b,2)[0] for g in dev.values()]
                    d=cv.absdiff(x,y)[:,:,:3]
                    peak=d.max(axis=2)
                    h,width=peak.shape
                    w.writerow([name,i+start-2,width,h,int((peak>0).sum()),round(float(d.mean()),6),int((peak>8).sum())])

def collect(out,dest):
    rows=read(out/'adjacent.csv')
    assert len(rows)==400
    rates={r['clip']:float(r['fps']) for r in read(out/'inputs.csv')}
    result=[]
    for c in ['all','60fps','30fps',*rates]:
        data=[r for r in rows if c in ['all',r['clip'],str(round(rates[r['clip']]))+'fps']]
        pct=[100*int(r['over8'])/(int(r['width'])*int(r['height'])) for r in data]
        result.append([c,len(data),sum(int(r['changed'])>0 for r in data),sum(x>1 for x in pct),round(max(pct),4)])
    save(dest,'adjacent','group pairs changed above1pct peak_pct',result)

if __name__=='__main__':
    if len(sys.argv)==2:evaluate(Path(sys.argv[1]))
    else:collect(Path(sys.argv[1]),Path(sys.argv[2]))
