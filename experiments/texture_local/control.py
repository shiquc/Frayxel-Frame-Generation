"""Check the ten original titles and a hard fallback on fixed risk windows."""
from experiments.texture_local.run import *

def run_checks(root):
    work=root/'control'
    prepare(work)
    with ExitStack() as stack:
        dev={c:stack.enter_context(testdev(work,c,['base','local'])) for c in (1,0)}
        games(work,dev)
        for g in dev.values():
            a=np.zeros((64,64,4),np.uint8)
            pair(g['local'],a,a,2)
        ab={c:{'base':g['base'],**stack.enter_context(testdev(work,c,['veto']))} for c,g in dev.items()}
        for s in ['repeat','confirm','main']:
            src=fixed.frozen(work/s,s)
            subset={c:v for c,v in src.items() if c in ('8','faster-rockets','network-selection')}
            evaluate(work,s,subset,ab)

if __name__=='__main__':run_checks(Path(sys.argv[1]))
