"""Render registered T600 crops from identical coordinates. Check all three full-image scores."""
from experiments.texture_margin.run import *
from experiments.texture_margin.report import collect
from experiments.texture_check.report import group,delta

def examples(work):
    out=work/'crops'
    prepare(out)
    # Reproduce the largest absolute recoveries and remaining failures in previously affected clips.
    chosen={}
    for stage in ['repeat','confirm','city']:
        for (clip,),v in group([r for r in collect(work,stage) if r['card']=='1'],'clip').items():
            if clip not in ('faster-rockets','network-selection','8','adapt-c191705','20'):continue
            pairs=list(zip(*group(v,'method').values()))
            for tag,fn in [('recover',lambda z:z[1]['sse'][1]-z[0]['sse'][1]),
                           ('loss',lambda z:z[0]['sse'][1]-z[0]['sse'][0])]:
                r,x=max(pairs,key=fn)
                chosen.setdefault(clip,[]).append((tag,r,x))
    with patch.object(probe,'code',code),patch.dict(probe.FMT,margin=8),devices(out,1,['base','half4','margin']) as dev:
        with (out/'crops.csv').open('x',newline='') as f:
            log=table(f,'clip kind start n slot x y half4 margin')
            for path,row,mode in fixed.clips():
                c=row['id']
                if c not in chosen:continue
                windows=sorted({int(r['window']) for _,r,_ in chosen[c]})
                for start,seq in fixed.read(path,mode,windows):
                    for tag,r,x in chosen[c]:
                        if int(r['window'])!=start:continue
                        i,n,j=[int(r[k]) for k in ['start','n','slot']]
                        off=i-start
                        ref=seq[off+j]
                        images=[pair(g,seq[off],seq[off+n],n)[j-1] for g in dev.values()]
                        assert [round(cv.norm(ref,v,cv.NORM_L2SQR)) for v in images]==[r['sse'][0],x['sse'][1],r['sse'][1]]
                        base,old,new=[peak(z,ref).astype(np.float32) for z in images]
                        diff=old-new if tag=='recover' else new-base
                        _,_,_,(u,v)=cv.minMaxLoc(cv.boxFilter(diff,-1,(64,48)))
                        u=max(0,min(ref.shape[1]-240,u-120))
                        v=max(0,min(ref.shape[0]-144,v-72))
                        crop=np.hstack([im[v:v+144,u:u+240] for im in [ref,*images]])
                        assert cv.imwrite(str(out/(c+'_'+tag+'.png')),cv.cvtColor(crop,cv.COLOR_RGBA2BGR))
                        log.writerow([c,tag,i,n,j,u,v,delta(*x['sse']),delta(*r['sse'])])

if __name__=='__main__':examples(Path(sys.argv[1]))
