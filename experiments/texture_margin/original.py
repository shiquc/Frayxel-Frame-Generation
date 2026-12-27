"""Check the original ten titles and isolate packed-luma conversion on grids."""
from experiments.texture_margin.run import *

def aux(name):
    if name=='plain':
        return edit(original('half4'),'cost += (max(size.x,size.y)>400 ? 0.91 : 1.75)*abs(a.zw-b.wz);','cost += 0.0;')
    return code(name)

def run(work):
    prepare(work)
    with patch.object(probe,'code',aux),patch.dict(probe.FMT,plain=8,margin=8),ExitStack() as stack:
        dev={c:stack.enter_context(devices(work,c,['base','margin'])) for c in [1,0]}
        games(work,dev)
    control(work)

def control(work):
    raw=work/'control'
    raw.mkdir()
    with patch.object(probe,'code',aux),patch.dict(probe.FMT,plain=8):
        for c in [1,0]:
            with devices(work,c,['base','plain']) as g,patch.object(retest,'OUT',raw.parent/'stats'):
                (work/'stats').mkdir(exist_ok=True)
                retest.controls(raw,c,g)

if __name__=='__main__':run(Path(sys.argv[1]))
