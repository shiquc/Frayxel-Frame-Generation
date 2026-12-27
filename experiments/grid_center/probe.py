"""Move the fine-level matching stencil, keeping the original grid coordinates."""
from experiments.edge_interp.probe import *
from experiments.edge_interp import bench,timing
from experiments.coarse_keep.run import flow_grid as read_grid

HERE=Path(__file__).parent
CONFIG={'away':(1,''),'half':(.5,''),'toward':(1,'TOWARD'),'steep':(1,'STEEP'),
        'axis':(1,'AXIS'),'fixed':(1,'FIXED')}

def shader(m):
    s=SOURCE_FILE.read_text(encoding='utf8')
    if m=='same':return s
    if m in ('blend','cross','corners'):
        code=(HERE/'support.hlsl').read_text(encoding='utf-8-sig')
        s=edit(s,'void refineHalf(',code+'\nvoid refineHalf(')
        s=edit(s,'float2 patchCosts(', (HERE/'center.hlsl').read_text(encoding='utf-8-sig')+'\nfloat2 patchCosts(')
        begin=s.index('    float cost = patchCost(p, best, reverse, spacing);',s.index('float2 search('))
        end=s.index('\n#else\n#ifdef FX_SPARSE_GRID',begin)
        section=s[begin:end].replace('patchCost(p,','weightedCost(p,sampleAt,')
        s=s[:begin]+'    float2 sampleAt = samplingCenter(p,reverse);\n'+section+s[end:]
        return '#define AMP 1\n#define '+m.upper()+' 1\n'+s
    amp,flag=CONFIG[m]
    code=(HERE/'center.hlsl').read_text(encoding='utf-8-sig')
    mark='float2 patchCosts('
    s=edit(s,mark,code+'\n'+mark)
    begin=s.index('    float cost = patchCost(p, best, reverse, spacing);',s.index('float2 search('))
    end=s.index('\n#else\n#ifdef FX_SPARSE_GRID',begin)
    section=s[begin:end].replace('patchCost(p,','patchCost(sampleAt,')
    s=s[:begin]+'    float2 sampleAt = samplingCenter(p,reverse);\n'+section+s[end:]
    return '#define AMP '+str(amp)+'\n'+('#define '+flag+' 1\n' if flag else '')+s

@contextmanager
def devices(out,card,names):
    assert names[0]=='base'
    with ExitStack() as stack:
        dev={}
        for m in names:
            with patch.dict(os.environ,FRAYXEL_DLL=str(out/'build/Release/probe.dll')):
                g=stack.enter_context(D3D11(card,shader=SOURCE_FILE))
            assert g.embedded_shaders
            if m!='base':
                path=out/(m+'.hlsl')
                src=shader(m)
                if path.exists():assert path.read_text(encoding='utf8')==src
                else:path.write_text(src,encoding='utf8')
                swap=g.lib.fxSwapFine
                swap.argtypes=[ct.c_void_p,ct.c_wchar_p]
                if swap(g.handle,str(path)):raise RuntimeError(g.lib.fxLastError())
            dev[m]=g
        yield dev

def parent(g,shape,level):
    assert level==0
    return read_grid(g,shape,1)

if __name__=='__main__':
    out=Path(sys.argv[1])
    job=sys.argv[2]
    if job=='time':
        with patch.object(timing,'methods',devices):
            timing.measure(out,'time',['base',*sys.argv[3:]])
    else:
        with patch.object(bench,'methods',devices),patch.object(bench,'flow_grid',parent):
            bench.test(out,job,int(sys.argv[3]),['base',*sys.argv[5:]],out/sys.argv[4])
