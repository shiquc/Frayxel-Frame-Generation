"""Phase sweep and stage ablation using the same grid. Offline only."""
from experiments.phase_trace.probe import *

def crop(x):
    return x[380:540,835:1091]

def run(work,card,tag='checked'):
    out=work/f'{tag}{card}'
    out.mkdir()
    before=history(card)
    with ExitStack() as stack:
        def writer(name,cols):
            f=stack.enter_context((out/(name+'.csv')).open('x',newline='',buffering=1))
            return table(f,'clip center group method slot '+cols)
        scan=writer('scan','tick sse crop')
        stage=writer('stage','kind sse crop')
        flags=writer('flags','fallback miss bias')
        check=writer('check','different_bytes max_difference')
        stock=stack.enter_context(methods(work,card,['base','agree']))
        dev=stack.enter_context(methods(work,card,['base','agree']))
        hooks={m:bind(work,g) for m,g in dev.items()}
        for k,s in scenes():
            print(card,k,flush=True)
            for j,(m,g) in enumerate(dev.items()):
                key=(*k,m)
                def render(mode):
                    hooks[m](mode)
                    u=pair(g,s[0],s[-1],4)
                    if mode:assert np.array_equal(grid,flow_grid(g,s[0].shape,0))
                    return u
                original=pair(stock[m],s[0],s[4],4)
                ref=render(0)
                grid=flow_grid(g,s[0].shape,0)
                assert np.array_equal(grid,flow_grid(stock[m],s[0].shape,0))
                for i,x in enumerate(original,1):
                    assert sse(x,s[i])==before[(*k,i)][j],(key,i,sse(x,s[i]),before[(*k,i)][j])
                    diff=cv.absdiff(x,ref[i-1])
                    check.writerow([*key,i,np.count_nonzero(diff),diff.max()])
                def score(log,i,name,x):
                    log.writerow([*key,i,name,sse(x,s[i]),sse(crop(x),crop(s[i])) if k==FOCUS else ''])
                for n,name in enumerate(['final','a','b','raw_warp','repaired','biased']):
                    u=render(n) if n else original
                    for i,x in enumerate(u,1):
                        score(stage,i,name,x)
                        if card==1 and k==FOCUS:rgbwrite(out/f'{m}_{name}_{i}.png',crop(x))
                if card==1:
                    for n,side in [(6,'a'),(7,'b')]:
                        u=render(n)
                        # Cache only the sampled displacements on externally tracked points.
                        from experiments.phase_trace.tracks import sample
                        sample(out,k,m,side,s,u)
                if k==FOCUS:
                    for i,x in enumerate(render(8),1):
                        a,b,c=crop(x)[:,:,:3].mean((0,1))/255.
                        flags.writerow([*key,i,a,4*b,c-.5])
                def sweep(t,x):
                    for i in (1,2,3):score(scan,i,t,x)
                    if k==FOCUS and card==1:rgbwrite(out/f'{m}_t{t}.png',crop(x))
                sweep(0,s[0])
                sweep(10,original[1])
                sweep(20,s[4])
                for t in range(1,10):
                    u=render(10+t)
                    if t==5:
                        assert np.array_equal(u,ref)
                        u=original
                    sweep(t,u[0])
                    sweep(20-t,u[2])
            if k==FOCUS and card==1:
                for i,x in enumerate(s):rgbwrite(out/f'true_{i}.png',crop(x))

if __name__=='__main__':
    cv.setNumThreads(2)
    for card in sys.argv[2:]:run(Path(sys.argv[1]),int(card))
