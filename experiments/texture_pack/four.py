"""Reduce the cost of computing the first contrast plane, keeping its format fixed."""
from experiments.texture_pack.probe import *
from experiments.texture_pack.report import performance,quality,OUT

FOUR=['base','lower','strata','half4']
def run(work):
    out=work/'four'
    out.mkdir()
    with ExitStack() as stack:
        dev={c:stack.enter_context(devices(work,c,FOUR)) for c in [1,0]}
        for c,g in dev.items():check(work,c,g)
        # The other run ends with its last image. Timing must not overlap it.
        import time
        for i in range(150):
            if len(load(work,'games'))==5120:break
            time.sleep(2)
        else:raise RuntimeError('First replay unfinished')
        timing(out,dev,FOUR)
        games(out,dev)

def summarize(work):
    dest=OUT/'four'
    dest.mkdir(exist_ok=True,parents=True)
    performance(work/'four',dest,FOUR)
    quality(work/'four',dest,FOUR)
if __name__=='__main__':
    w=Path(sys.argv[1])
    if 'report' not in sys.argv:run(w)
    summarize(w)
