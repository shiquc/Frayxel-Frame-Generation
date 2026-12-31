"""Paired D3D11 timestamps. Run separately from other tests."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test import ct, np, csv, Bands, Timing, out, scene, cases, rail, performance, balanced


def inputs():
    # Same active / bypassed patterns as the previous Windows experiment.
    for name,pitch,delta in [('dense',8,7.5),('fast',16,26.5)]:
        f,_=scene('tilted',pitch,delta,0,123,1920,1080)
        yield name,f
    first=next(cases('real'),None)
    if first:
        _,seq,_=first
        f,_=rail(seq,8,7.5,.20,0)
        yield 'partial',f
        yield 'game',seq
        # First overlay with both devices reporting local-only matching.
        _,example,_=next(row for row in cases('real') if row[0]=='adapt-r143596_596')
        local,_=rail(example,8,7.5,.20,1)
        yield 'band',local


def run(card,band_only=False):
    modes=[0,128] if performance or balanced else [0,8,16,128]
    with Bands(card) as p,(out/f'time-{card}.csv').open('a' if band_only else 'w',newline='') as file:
        w=csv.writer(file)
        if not band_only:
            w.writerow('name,n,rep,mode,flow,fusion,global,bands'.split(','))
        for name,frames in inputs():
            if band_only and name!="band":
                continue
            a,b=p._inputs(frames[0],frames[-1])
            for n in (2,6):
                dst=np.empty((n-1,1080,1920,4),'uint8')
                for rep in range(-4,20):
                    j=rep%len(modes)
                    order=modes[j:]+modes[:j]
                    if (rep//len(modes))%2:
                        order.reverse()
                    for mode in order:
                        p.mode(a,mode)
                        t=Timing()
                        for attempt in range(4):
                            if p.lib.fxInterpolate(p.handle,1920,1080,a.ctypes.data,b.ctypes.data,n,
                                                   dst.ctypes.data,dst.nbytes,ct.byref(t)):
                                p._fail()
                            if min(t.flow_ms,t.fusion_ms)>0:
                                break
                        else:
                            raise ValueError('Timestamp failure')
                        if rep>=0:
                            w.writerow([name,n,rep,mode,t.flow_ms,t.fusion_ms,*p.diag()])
                file.flush()
                print(name,n,flush=True)


if __name__=='__main__':
    run(int(sys.argv[1]),'--append-band' in sys.argv)
