"""Hold the original coarser grids. Restore baseline before each new direction."""
from experiments.grid_shift.run import *
import ctypes as ct

def isolate(out):
    build=out/'freeze'
    with ExitStack() as stack:
        log=table(stack.enter_context((out/'levels.csv').open('x',newline='',buffering=1)),
                  'level to_full_l1 to_full8 to_full32 '+COLS)
        dev={k:stack.enter_context(devices(build,k,['base']))['base'] for k in (1,0)}
        def mode(g,level,x=0,y=0,init=False):
            switch=g.lib.fxFreeze
            switch.argtypes=[ct.c_void_p,ct.c_wchar_p,ct.c_int,ct.c_int,ct.c_int]
            if switch(g.handle,str(build/'offset.hlsl') if init else None,level,x,y):
                raise RuntimeError(g.lib.fxLastError())
        for g in dev.values():mode(g,-1,init=True)
        for c,i,group,k,s in clips():
            if k not in (0,6,16): continue
            print(c,i,flush=True)
            a,ref,b=s[1:4]
            for card,g in dev.items():
                mode(g,-1)
                raw,cut=render(g,a,b,2)
                score=Score(ref,a,b,raw[0])
                for x,y in [(0,0),(1,0),(4,0),(0,1),(8,0)]:
                    u,v=shift(a,x,y),shift(b,x,y)
                    mode(g,-1)
                    full,ct1=render(g,u,v,2)
                    clean=pair(g,a,b,2)
                    assert np.array_equal(clean,raw)
                    # Going from fine to coarse never overwrites a later required parent.
                    for level in range(5):
                        mode(g,level,x,y)
                        z=pair(g,u,v,2)[0]
                        d=peak(roi(z,x,y),roi(full[0],x,y))
                        log.writerow([level,round(cv.norm(roi(z,x,y),roi(full[0],x,y),cv.NORM_L1)),
                            count(mask(d,8)),count(mask(d,32)),c,i,group,k,2,1,card,x,y,cut,ct1,
                            *score.measure(z,x,y)])
if __name__=='__main__':
    isolate(Path(sys.argv[1]))
