"""Paired order-swapped timings. No simultaneous rendering on the other GPU."""
from experiments.texture_pack import retest, probe
from experiments.texture_pack.probe import *
OUT=Path(__file__).resolve().parent/'results'

def bench(work,dev,name="margin",dest=OUT):
    dest.mkdir(parents=True,exist_ok=True)
    data=list(islice(pairs(TMP),4))
    for card,g in dev.items():
        with (work/f'repeat{card}.csv').open('x',newline='',buffering=1) as f:
            log=table(f,'card method clip n round kind flow compose')
            for clip,(a,b) in data[::-1]:
                for n in (4,2):
                    ref={m:pair(g[m],a,b,n) for m in g}
                    buf=np.empty_like(ref['base'])
                    for j in range(-8,24):
                        for m in (list(g) if j%2 else list(g)[::-1]):
                            x,y=rgba(g[m],a,b,n,buf)
                            assert min(x,y)>0 and np.array_equal(ref[m],buf)
                            if j>=0:log.writerow([card,name,clip,n,j,m,x,y])
        with patch.object(retest,'OUT',dest):retest.summarize(work,card)


if __name__=='__main__':
    from experiments.texture_margin.precision import separate
    import time
    root=Path(sys.argv[1])
    work=root/'precise'
    with patch.object(probe,'code',separate),patch.dict(probe.FMT,precise=8),ExitStack() as stack:
        dev={c:stack.enter_context(devices(work,c,['base','precise'])) for c in [1,0]}
        # Do not time two workloads concurrently.
        for _ in range(300):
            if (root/'repeat0.csv').exists() and len(load(root,'repeat0'))==384:break
            time.sleep(2)
        else:raise TimeoutError('Waiting for main timings')
        time.sleep(3)
        bench(work,dev,'precise',OUT/'precise')
