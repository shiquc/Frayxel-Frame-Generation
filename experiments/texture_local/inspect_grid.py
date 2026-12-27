"""Read only the pre-search detection flags through a separate offline shader."""
from experiments.texture_local.run import *
from experiments.coverage.diagnose import flow_grid

def flags(name):
    # No prior or motion is an input to the detector, so this independent pass
    # can store each layer's flags in place of its vectors. Never score its RGB.
    assert name=='flags'
    return edit(shader('local'),
        'nextVectors[id] = float4(search(p, prior.xy, false), search(p, prior.zw, true));',
        'nextVectors[id]=float4(changed,strongest,isolated ? 1.0 : 0.0,detailWeight.x);')

def inspect(work):
    out=work/'inspect'
    prepare(out)
    chosen={'8':(149,346,0),'network-selection':(96,706,607),'faster-rockets':(807,679,968)}
    rows=[]
    with patch.object(probe,'code',flags),patch.dict(probe.FMT,flags=8),devices(out,1,['flags']) as dev:
        g=dev['flags']
        for path,row,mode in fixed.clips():
            c=row['id']
            if c not in chosen:continue
            start,x,y=chosen[c]
            _,seq=next(fixed.read(path,mode,[start]))
            a,b=seq[0],seq[2]
            pair(g,a,b,2)
            for level in (2,3,4):
                step=4<<level
                z=flow_grid(g,a.shape,level)/(1<<level)
                assert z[:,:,0].min()>=0 and z[:,:,0].max()<=17
                assert np.all((z[:,:,2]==0)|(z[:,:,2]==1))
                yy,xx=np.mgrid[:z.shape[0],:z.shape[1]]
                xx=(xx+.5)*step
                yy=(yy+.5)*step
                for region,mask in [('crop',(xx>=x)&(xx<x+256)&(yy>=y)&(yy<y+152)),
                                    ('full',xx>=0)]:
                    cells=z[mask]
                    rows.append(dict(clip=c,start=start,level=level,region=region,cells=len(cells),
                        triggered=int(cells[:,2].sum()),more_than_six=int((cells[:,0]>6).sum()),
                        weak=int(((cells[:,0]<=6)&(cells[:,2]==0)).sum()),
                        mean_weight=round(float(cells[:,3].mean()),5)))
                np.save(out/f'{c}_{level}.npy',z)
    stats.save(OUT/'flags.csv',rows)

if __name__=='__main__':inspect(Path(sys.argv[1]))
