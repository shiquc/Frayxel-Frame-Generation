"""Look at the coarse vectors and brightness of registered counterexamples."""
from experiments.coarse_adapt.blind import *
from experiments.coarse_adapt.periodic import scenes
from experiments.turn_scenes.scan import rank as point_rank
def measure(out):
    with methods(out.parent,1,NAMES) as dev:
        stats=[]
        def inspect(c,i,n,a,b):
            fields=[]
            for g in dev.values():
                pair(g,a,b,n)
                fields.append(flow_grid(g,a.shape,5).reshape(-1,2))
            before,after=fields
            keep=(before!=after).any(1)
            y0,y1=[cv.cvtColor(im,cv.COLOR_RGBA2GRAY) for im in (a,b)]
            d=cv.subtract(y1,y0,dtype=cv.CV_16S)
            ext=point_rank(*[cv.resize(y,(320,180)) for y in (y0,y1)])
            vals=[np.linalg.norm(q[keep],axis=1) for q in fields]
            stats.append([c,i,n,int(keep.sum()),round(float(d.mean()),4),round(float((d>5).mean()),4),round(float((d< -5).mean()),4),
                          *ext[:3],*[round(float(np.median(v)),3) if v.size else 0 for v in vals]])
        for c,i,kind,tag,s in frames(out):
            if (c,i) in [('s207921',68),('w184403',374),('v10035',107),('p114024',890),('w99914',383)]:
                for n in (2,4):inspect(c,i,n,s[2-n//2],s[2+n//2])
        for motif,period,dx,dy,s in scenes():
            if (motif,period,dx,dy)==('fence',96,32,12):inspect('fence96','32_12',4,s[0],s[-1])
        save(DEST/'holdout','vectors','clip center n changed_cells gray_delta brighter5 darker5 dx320 dy180 support median_speed_before median_speed_after',stats)

if __name__=='__main__':measure(Path(sys.argv[1])/'blind')
