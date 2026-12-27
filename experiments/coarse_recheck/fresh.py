"""Unseen controlled cases for repeated structures and exposure ramps."""
from experiments.coarse_recheck.probe import *
from experiments.stroke.timing import pairs
from itertools import islice

def extra_cases():
    # Keep the raw crops inside one larger texture, without wraparound.
    rng=np.random.default_rng(16097)
    y,x=np.ogrid[:1000,:1680]
    for period,slope in [(44,0.0),(70,.5),(88,-.25),(104,.125),(132,-.375)]:
        border=((x+slope*y)%period)<period*.25
        texture=cv.resize(rng.integers(0,256,(125,210),dtype=np.uint8),(1680,1000))
        image=cv.cvtColor((.7*np.where(border,40,178)+.3*texture).astype(np.uint8),cv.COLOR_GRAY2RGBA)
        for dx,dy in [(6,0),(-12,6),(18,-4),(-24,8),(29,10),(32,-13),(-38,15),(42,20),(-46,-10),(54,-20),(64,10),(78,-30)]:
            seq=[image[140+dy*j:860+dy*j,200+dx*j:1480+dx*j].copy() for j in range(-2,3)]
            yield f'rail{period}',f'{dx}_{dy}','rails',seq
    # Vary brightness linearly, with and without displacement. These are
    # rendered controls made from stills, not game interpolation scores.
    for tag,(a,b) in islice(pairs(TMP),4):
        for dx,dy in [(0,0),(6,2),(44,21)]:
            for gain in (-48,-24,24,48):
                seq=[]
                for j in range(-2,3):
                    image=a[180+dy*j:900+dy*j,320+dx*j:1600+dx*j]
                    seq.append(cv.add(image,(gain*j/4,)*3+(0,)))
                yield tag,f'{dx}_{dy}_{gain}','ramp' if dx<10 else 'rampfast',seq

def extra(out,card,dev):
    with (out/f'extra-{card}.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'clip center group n card method cells cut sse')
        for c,i,group,s in extra_cases():
            for m,g in dev.items():
                u=pair(g,s[0],s[4],4)
                flow=flow_grid(g,s[0].shape,5).reshape(-1,2)
                if m=='base':
                    ref=u
                    orig=flow
                    baseline=sum(round(cv.norm(r,x,cv.NORM_L2SQR)) for r,x in zip(s[1:-1],u))
                count=int((flow!=orig).any(1).sum())
                if not count:
                    assert np.array_equal(ref,u)
                    sse=baseline
                else:sse=sum(round(cv.norm(r,x,cv.NORM_L2SQR)) for r,x in zip(s[1:-1],u))
                log.writerow([c,i,group,4,card,m,count,int(flow[0,0]>=16384),sse])
