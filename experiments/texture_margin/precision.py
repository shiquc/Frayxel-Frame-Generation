"""Diagnostic only. Keep exactly the same texture terms and restore the FP16 luma reads."""
from experiments.texture_margin.run import *

def separate(name):
    assert name=='precise'
    return edit(code('margin'),'cost.xy += abs(a.xy - b.yx);','''float2 la = luma.SampleLevel(linearClamp, p / size, 0);
            float2 lb = luma.SampleLevel(linearClamp, (p + delta) / size, 0);
            cost.xy += abs(la - lb.yx);''')

def control(work):
    prepare(work)
    with patch.object(probe,'code',separate),patch.dict(probe.FMT,precise=8),ExitStack() as stack:
        dev={c:stack.enter_context(devices(work,c,['base','precise'])) for c in [1,0]}
        with patch.object(retest,'OUT',work/'stats'):
            (work/'stats').mkdir()
            for c,g in dev.items():retest.controls(work,c,g)
        src=fixed.frozen(work/'repeat','repeat')
        fixed.run(work/'repeat',src,dev)
        src=fixed.frozen(work/'confirm','confirm')
        fixed.run(work/'confirm',{'8':src['8']},dev)

if __name__=='__main__':control(Path(sys.argv[1]))
