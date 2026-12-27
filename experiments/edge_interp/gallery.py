"""Locate both improvements and regressions, using reference frames only for scoring."""
from experiments.edge_interp.bench import *

def gallery(p):
    dst=p/'crops'
    dst.mkdir()
    with methods(p,1,['base','agree_both']) as dev,(dst/'boxes.csv').open('x',newline='') as f:
        log=table(f,'tag frame x y base test gain')
        for job in ['grid','hd']:
            records=load(p/(job+'1'),'quality')
            for c,i,group,s in cases(job):
                n=len(s)-1
                rows=[r for r in records if r['clip']==c and int(r['center'])==i and int(r['n'])==n]
                if not rows:continue
                a,b=[pair(g,s[0],s[-1],n) for g in dev.values()]
                for m,z in [('base',a),('agree_both',b)]:
                    assert sum(round(cv.norm(x,y,cv.NORM_L2SQR)) for x,y in zip(s[1:-1],z))==int(next(r for r in rows if r['method']==m)['sse'])
                for j,(ref,u,v) in enumerate(zip(s[1:-1],a,b),1):
                    frame=i+j if job=='hd' else i-n//2+j
                    # Rank a small area. Show larger crops around the local score.
                    delta=cv.subtract(peak(u,ref),peak(v,ref),dtype=cv.CV_32F)
                    score=cv.boxFilter(delta,-1,(48,32))[40:-40,64:-64]
                    lo,hi,pl,ph=cv.minMaxLoc(score)
                    for sign,(x,y) in [('plus',ph),('minus',pl)]:
                        tag=f'{c}-{i}-{n}-{j}-{sign}'
                        crops=[z[y:y+80,x:x+128] for z in (ref,u,v)]
                        e=[cv.norm(crops[0],r,cv.NORM_L1)/(128*80*3) for r in crops[1:]]
                        log.writerow([tag,frame,x,y,round(e[0],4),round(e[1],4),round(e[0]-e[1],4)])
                        assert cv.imwrite(str(dst/(tag+'.png')),cv.cvtColor(np.hstack(crops),cv.COLOR_RGBA2BGR))
        print('done')

if __name__=='__main__':gallery(Path(sys.argv[1]))
