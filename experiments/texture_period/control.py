"""Compare restored luma alone and repetition weighting alone on the risk set."""
from experiments.texture_period.run import *
from experiments.coarse_adapt.periodic import scenes
from experiments.texture_pyramid.control import cases

def surfaces(work,dev):
    with (work/'pattern.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'card kind period dx dy method sse')
        for label,items in [('grid',cases()),('surface',scenes())]:
            print(label,flush=True)
            for kind,period,dx,dy,s in items:
                for card,gpus in dev.items():
                    for m,g in gpus.items():
                        if label=='grid' and m=='period':continue
                        u=pair(g,s[0],s[4],4)
                        pad=144 if label=='grid' else 160
                        roi=np.s_[pad:-pad,pad:-pad,:]
                        err=sum(round(cv.norm(x[roi],r[roi],cv.NORM_L2SQR)) for x,r in zip(u,s[1:4]))
                        log.writerow([card,kind,period,dx,dy,m,err])

def control(work):
    prepare(work)
    with ExitStack() as stack:
        dev={c:stack.enter_context(open_dev(work,c,['base','period'])) for c in [1,0]}
        games(work,dev)
        for card,g in dev.items():
            for gpu in g.values():
                a=np.zeros((64,64,4),np.uint8)
                pair(gpu,a,a,2)
        # Keep only the test pair at full size during additional real-frame runs.
        extra={c:stack.enter_context(open_dev(work,c,['direct','packed'])) for c in dev}
        ab={c:dict(base=dev[c]['base'],**extra[c]) for c in dev}
        for stage in ['repeat','confirm']:
            src=fixed.frozen(work/stage,stage)
            if stage=='confirm':src={'8':src['8']}
            evaluate(work,stage,src,ab)
        surfaces(work,{c:{**dev[c],**extra[c]} for c in dev})

if __name__=='__main__':control(Path(sys.argv[1]))
