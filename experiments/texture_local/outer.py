"""First run the risk set. The complementary windows are measured by extend.py."""
from experiments.texture_local.run import *

def outer(name):
    assert name=='outer'
    s=shader('veto')
    marker='static float changed, strongest;'
    s=edit(s,marker,(HERE/'outer.hlsl').read_text(encoding='utf-8-sig')+'\n'+marker)
    return edit(s,'if(isolated) detailWeight=0;',
                'if(isolated || (strongest>=9.0/255.0 && quietSurround(int2(p))>=9)) detailWeight=0;')

def run_outer(root):
    work=root/'outer'
    prepare(work)
    with patch.object(probe,'code',outer),patch.dict(probe.FMT,outer=8),ExitStack() as stack:
        dev={c:stack.enter_context(devices(work,c,['base','outer'])) for c in (1,0)}
        for s in ['confirm','repeat','main']:
            src=fixed.frozen(work/s,s)
            evaluate(work,s,{c:v for c,v in src.items() if c in ('8','faster-rockets','network-selection')},dev)

if __name__=='__main__':run_outer(Path(sys.argv[1]))
