"""Verify fixed comparison crops and time the secondary detector separately."""
from experiments.texture_local.outer import *
from experiments.texture_local.report import collect,key,delta
import time

def check(root):
    work=root/'outer'
    with patch.object(probe,'code',outer),patch.dict(probe.FMT,outer=8),ExitStack() as stack:
        dev={c:stack.enter_context(devices(work,c,['base','outer'])) for c in (1,0)}
        for i in range(500):
            if (root/'repeat0.csv').exists() and len(stats.read(root/'repeat0.csv'))==384:break
            time.sleep(1)
        else:raise RuntimeError('Wait for main benchmark')
        time.sleep(3)
        bench(work,dev,'outer',OUT/'outer')
        dest=work/'pictures'
        dest.mkdir()
        rows=stats.read(OUT/'examples.csv')
        for stage in ['repeat','confirm','main']:
            src=fixed.frozen(dest/stage,stage)
            scores={key(r):r for r in collect(work,stage,'outer')}
            for c in ['network-selection','8','faster-rockets']:
                if c not in src:continue
                for w,s in fixed.read(*src[c]):
                    for r in rows:
                        a,n,j,x,y=map(int,[r[k] for k in ['start','n','slot','x','y']])
                        if r['stage']!=stage or c!=r['clip'] or not w<=a<w+32:continue
                        k=tuple(map(str,[c,w,a,n,j,1]))
                        ref=s[a-w+j]
                        frames=[pair(g,s[a-w],s[a-w+n],n)[j-1] for g in dev[1].values()]
                        assert [round(cv.norm(ref,f,cv.NORM_L2SQR)) for f in frames]==list(scores[k]['sse'])
                        r['outer']=delta(*scores[k]['sse'])
                        crop=np.hstack([f[y:y+152,x:x+256] for f in [ref,*frames]])
                        assert cv.imwrite(str(dest/(c+'_'+stage+'_'+r['kind']+'.png')),cv.cvtColor(crop,cv.COLOR_RGBA2BGR))
        assert all('outer' in r for r in rows)
        stats.save(OUT/'outer/examples.csv',rows)

if __name__=='__main__':check(Path(sys.argv[1]))
