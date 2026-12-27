"""Keep the largest positive and negative local changes for each rule, without annotations."""
from experiments.forward_project.run import *
from experiments.grid_shift.report import load
from experiments.grid_shift.run import peak,table,cv

def gallery(work,job):
    dst=work/('gallery' if job=='grid' else 'actions')
    dst.mkdir()
    rows=load(work/(job+'1'),'quality')
    if job=='grid':rows+=load(work/'cross1','quality')
    names=['base','front','match','cross']
    best={}
    with methods(work,1,names) as dev:
        for c,i,group,s in bench.cases(job):
            n=len(s)-1
            if group=='control':continue
            scores={r['method']:int(r['sse']) for r in rows if r['clip']==str(c) and int(r['center'])==i and int(r['n'])==n}
            out={m:pair(g,s[0],s[-1],n) for m,g in dev.items()}
            for m,z in out.items():
                assert sum(round(cv.norm(x,y,cv.NORM_L2SQR)) for x,y in zip(s[1:-1],z))==scores[m]
            for j,ref in enumerate(s[1:-1]):
                base=out['base'][j]
                orig=peak(base,ref)
                for m in names[1:]:
                    v=out[m][j]
                    delta=cv.subtract(orig,peak(v,ref),dtype=cv.CV_32F)
                    field=cv.boxFilter(delta,-1,(48,32))
                    lo,hi,p,q=cv.minMaxLoc(field)
                    for tag,score,(x,y) in [('better',hi,q),('worse',-lo,p)]:
                        key=m+'_'+tag
                        if key in best and score<=best[key][0]:continue
                        h,w=ref.shape[:2]
                        x,y=max(0,min(x-80,w-160)),max(0,min(y-48,h-96))
                        crop=np.hstack([z[y:y+96,x:x+160] for z in (ref,base,v)])
                        best[key]=(score,c,i,n,j+1,x,y,cv.cvtColor(crop,cv.COLOR_RGBA2BGR))
    with (dst/'boxes.csv').open('x',newline='') as f:
        log=table(f,'key delta clip center n slot x y')
        for key,record in best.items():
            log.writerow([key,*record[:-1]])
            assert cv.imwrite(str(dst/(key+'.png')),cv.resize(record[-1],None,fx=2,fy=2,interpolation=cv.INTER_NEAREST))

if __name__=='__main__':gallery(Path(sys.argv[1]),sys.argv[2] if len(sys.argv)>2 else 'grid')
