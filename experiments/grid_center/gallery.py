"""Inspect both methods on identical RGB crops, outside the repository."""
from experiments.grid_center.probe import *
from experiments.grid_shift.report import load

def gallery(p):
    dst=p/'crops'
    dst.mkdir()
    names=['base','half','blend']
    with devices(p,1,names) as dev,(dst/'boxes.csv').open('x',newline='') as f:
        log=table(f,'tag frame x y base half blend')
        for job in ('grid','hd'):
            records=load(p/(job+'1'),'quality')
            for c,i,group,s in bench.cases(job):
                n=len(s)-1
                rows={r['method']:int(r['sse']) for r in records if r['clip']==c and int(r['center'])==i and int(r['n'])==n}
                if not rows:continue
                out=[pair(dev[m],s[0],s[-1],n) for m in names]
                for m,z in zip(names,out):
                    assert sum(round(cv.norm(x,y,cv.NORM_L2SQR)) for x,y in zip(s[1:-1],z))==rows[m]
                for j,(ref,b,h,v) in enumerate(zip(s[1:-1],*out),1):
                    frame=i+j if job=='hd' else i-n//2+j
                    err=peak(b,ref)
                    for m,z in [('half',h),('blend',v)]:
                        delta=cv.subtract(err,peak(z,ref),dtype=cv.CV_32F)
                        score=cv.boxFilter(delta,-1,(64,40))[40:-40,64:-64]
                        lo,hi,pl,ph=cv.minMaxLoc(score)
                        for sign,(x,y) in [('plus',ph),('minus',pl)]:
                            tag=f'{c}-{i}-{n}-{j}-{m}-{sign}'
                            images=[q[y:y+80,x:x+128] for q in (ref,b,h,v)]
                            e=[round(cv.norm(images[0],r,cv.NORM_L1)/(128*80*3),4) for r in images[1:]]
                            log.writerow([tag,frame,x,y,*e])
                            assert cv.imwrite(str(dst/(tag+'.png')),cv.cvtColor(np.hstack(images),cv.COLOR_RGBA2BGR))

if __name__=='__main__':gallery(Path(sys.argv[1]))
