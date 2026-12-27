"""D3D11 RGBA standard mode. Retain real endpoint searches and all HUD guards."""
from experiments.edge_interp import probe,bench,timing
from experiments.edge_interp.probe import SOURCE_FILE,edit,Path,sys,patch,contextmanager,clips,pair,flow_grid,np

HERE=Path(__file__).parent
def shader(name):
    assert name in ['same','front','match','both','cross']
    s=SOURCE_FILE.read_text(encoding='utf8')
    code=(HERE/'project.hlsl').read_text(encoding='utf-8-sig')
    if name=='cross':
        cross=(HERE/'cross.hlsl').read_text(encoding='utf-8-sig')
        code=edit(code,'    int2 v = int2(round(reverse ?', '    float4 localHere=vectors[uint2(p+0.5)/4];\n'+cross+'\n    int2 v = int2(round(reverse ?')
        code=edit(code,'float weight=max(0.65*front,match);','float weight=front;')
    mark='Candidate warp(float2 p, bool reverse) {'
    s=edit(s,mark,code+'\n'+mark)
    if name!='same':
        s=edit(s,'#ifdef FX_FIXED_EDGES','''#ifndef BUILD_PROJECT
    rgb = projected(id,rgb,raw,a,b,error,miss);
#endif
#ifdef FX_FIXED_EDGES''')
    return '#ifdef BUILD_PROJECT\n#define luminance originalLuma\n#endif\n#define '+name.upper()+' 1\n'+s

@contextmanager
def methods(out,card,names):
    with patch.object(probe,'shader',shader),probe.methods(out,card,names) as dev:
        yield dev

def smoke(out):
    with methods(out,1,['base','same','front','match','both']) as dev:
        for c,i,_,k,s in clips():
            if k!=0:continue
            for n in [2,4]:
                a,b=s[2-n//2],s[2+n//2]
                u=pair(dev['base'],a,b,n)
                grid=flow_grid(dev['base'],a.shape,0)
                for m,g in dev.items():
                    if m=='base':continue
                    v=pair(g,a,b,n)
                    assert np.array_equal(grid,flow_grid(g,a.shape,0))
                    if m=='same':assert np.array_equal(u,v)
                    print(c,n,m,[int((x!=y).any(2).sum()) for x,y in zip(u,v)],flush=True)
            break

if __name__=='__main__':
    out=Path(sys.argv[1])
    job=sys.argv[2]
    if job=='smoke':smoke(out)
    elif job=='time':
        with patch.object(timing,'methods',methods):
            timing.measure(out,'time',['base',*sys.argv[3:]])
    else:
        with patch.object(bench,'methods',methods):
            bench.test(out,job,int(sys.argv[3]),['base',*sys.argv[5:]],out/sys.argv[4])
