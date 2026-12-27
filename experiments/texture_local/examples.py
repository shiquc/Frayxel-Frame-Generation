"""Re-render previous crops at their original coordinates, verify each full frame."""
from experiments.texture_local.run import *
from experiments.texture_local.report import collect,key,delta
from experiments.texture_period import report as pr

def examples(work):
    out=work/'crops'
    prepare(out)
    examples=stats.read(period.OUT/'examples.csv')
    clips={'network-selection','8','faster-rockets'}
    rows=[r for r in examples if r['clip'] in clips and r['kind'] in ['recover','loss']]
    with testdev(out,1,['base','period','local','veto']) as dev:
        for stage in ['repeat','confirm','main']:
            src=fixed.frozen(out/stage,stage)
            old,cur,other=[{key(r):r for r in dataset} for dataset in
                           [pr.collect(OLD,stage),collect(work,stage),collect(work/'control',stage,'veto')]]
            for c in sorted(clips.intersection(src)):
                path,mode,starts=src[c]
                for w,s in fixed.read(path,mode,starts):
                    for r in rows:
                        a,n,j,x,y=map(int,[r[k] for k in ['start','n','slot','x','y']])
                        if r['stage']!=stage or c!=r['clip'] or not w<=a<w+32:continue
                        k=tuple(map(str,[c,w,a,n,j,1]))
                        ref=s[a-w+j]
                        frames=[pair(g,s[a-w],s[a-w+n],n)[j-1] for g in dev.values()]
                        assert [round(cv.norm(ref,f,cv.NORM_L2SQR)) for f in frames]==[
                            old[k]['sse'][0],old[k]['sse'][1],cur[k]['sse'][1],other[k]['sse'][1]]
                        r.update(local=delta(*cur[k]['sse']),veto=delta(*other[k]['sse']))
                        crop=np.hstack([f[y:y+152,x:x+256] for f in [ref,*frames]])
                        assert cv.imwrite(str(out/(c+'_'+stage+'_'+r['kind']+'.png')),cv.cvtColor(crop,cv.COLOR_RGBA2BGR))
    assert len(rows)==12 and all('local' in r for r in rows)
    stats.save(OUT/'examples.csv',rows)

if __name__=='__main__':examples(Path(sys.argv[1]))
