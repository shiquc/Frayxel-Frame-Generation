"""Choose absolute gains/losses from T600, then re-render and verify all frames."""
from experiments.texture_period.run import *
from experiments.texture_period.report import collect,prev
from experiments.texture_check.report import group,delta

def examples(work):
    out=work/'crops'
    prepare(out)
    chosen={}
    for stage in ['repeat','confirm','main']:
        data=collect(work,stage,partial=True)
        ref={tuple(r[k] for k in ('clip','start','n','slot')):r for r in prev.collect(PRIOR,stage)
             if r['card']=='1' and r['method']=='half4'}
        for (c,),v in group([r for r in data if r['card']=='1'],'clip').items():
            if c not in ('8','faster-rockets','network-selection','1','19','10','20','9'):continue
            assert len(v) in (80,120)
            pairs=[(r,ref[tuple(r[k] for k in ('clip','start','n','slot'))]) for r in v]
            for tag,fn in [('gain',lambda z:z[0]['sse'][0]-z[0]['sse'][1]),
                           ('recover',lambda z:z[1]['sse'][1]-z[0]['sse'][1]),
                           ('loss',lambda z:z[0]['sse'][1]-z[0]['sse'][0])]:
                r,x=max(pairs,key=fn)
                chosen.setdefault(c,[]).append((stage,tag,r,x))
    with open_dev(out,1,['base','half4','period']) as dev:
        with (out/'crops.csv').open('x',newline='') as f:
            log=table(f,'clip stage kind start n slot x y half4 period')
            for path,row,mode in fixed.clips():
                c=row['id']
                if c not in chosen:continue
                windows=sorted({int(r['window']) for _,_,r,_ in chosen[c]})
                for start,seq in fixed.read(path,mode,windows):
                    for stage,tag,r,x in chosen[c]:
                        if int(r['window'])!=start:continue
                        i,n,j=[int(r[k]) for k in ['start','n','slot']]
                        off=i-start
                        ref=seq[off+j]
                        images=[pair(g,seq[off],seq[off+n],n)[j-1] for g in dev.values()]
                        assert [round(cv.norm(ref,v,cv.NORM_L2SQR)) for v in images]==[r['sse'][0],x['sse'][1],r['sse'][1]]
                        base,old,new=[peak(z,ref).astype(np.float32) for z in images]
                        diff={'gain':base-new,'recover':old-new,'loss':new-base}[tag]
                        _,_,_,(u,v)=cv.minMaxLoc(cv.boxFilter(diff,-1,(64,48)))
                        u=max(0,min(ref.shape[1]-256,u-128))
                        v=max(0,min(ref.shape[0]-152,v-76))
                        crop=np.hstack([im[v:v+152,u:u+256] for im in [ref,*images]])
                        assert cv.imwrite(str(out/(c+'_'+stage+'_'+tag+'.png')),cv.cvtColor(crop,cv.COLOR_RGBA2BGR))
                        log.writerow([c,stage,tag,i,n,j,u,v,delta(*x['sse']),delta(*r['sse'])])
    stats.save(OUT/'examples.csv',stats.read(out/'crops.csv'))

if __name__=='__main__':examples(Path(sys.argv[1]))
