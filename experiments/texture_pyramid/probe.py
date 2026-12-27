"""Score fine texture contrast alongside the existing luminance score."""
from experiments.coarse_keep.run import D3D11,edit,pair,flow_grid,ROOT,cv,np,patch,contextmanager,ExitStack,os,ct,Path,sys,rgba
from experiments.coarse_adapt.report import load,save,groups,total,change
from experiments.grid_shift.run import table,peak,TMP
from experiments.stroke.timing import pairs

HERE=Path(__file__).resolve().parent
NAMES=['base','weak','full','light']

def source(name):
    s=(ROOT/'frayxel/midpoint.hlsl').read_text(encoding='utf8')
    tag='[numthreads(8,8,1)]\nvoid shrink'
    s=edit(s,tag,(HERE/'detail.hlsl').read_text(encoding='utf-8-sig')+'\n'+tag)
    s=edit(s,'    nextLuma[p] = luma.SampleLevel(linearClamp, (2.0 * p + 1) / float2(w,h), 0);','''    float2 uv=(2.0*p+1)/float2(w,h);
    float2 mean=luma.SampleLevel(linearClamp,uv,0);
    nextLuma[p]=mean;
    writeDetail(p,mean,uv);''')
    mark='            cost += abs(a - b.yx);'
    if name=='neutral':return s
    if name=='light':
        return edit(s,mark,mark+'''
            if ((x==0 && (y==0 || abs(y)==2)) || (y==0 && abs(x)==2))
                cost += (max(size.x,size.y)>400 ? 0.91 : 1.75)*textureDifference(p,delta);''')
    weight={'weak':.10,'full':.35}[name]
    return edit(s,mark,mark+f'\n            cost += {weight}*textureDifference(p,delta);')

@contextmanager
def methods(work,card,names):
    with ExitStack() as stack:
        dev={}
        for name in names:
            stem='base' if name=='base' else 'probe'
            with patch.dict(os.environ,FRAYXEL_DLL=str(work/(stem+'.dll'))):
                g=stack.enter_context(D3D11(card,shader=work/(stem+'.hlsl')))
            assert g.embedded_shaders
            if name not in ('base','raw'):
                path=work/(name+'.hlsl')
                s=source(name)
                if path.exists():assert path.read_text(encoding='utf8')==s
                else:path.write_text(s,encoding='utf8')
                hook=g.lib.fxTextureTest
                hook.argtypes=[ct.c_void_p,ct.c_wchar_p]
                if hook(g.handle,str(path)):raise RuntimeError(g.lib.fxLastError())
            dev[name]=g
            print(card,name,flush=True)
        yield dev

def smoke(work,card,dev):
    a,b=next(pairs(TMP))[1]
    for w,h in [(1920,1080),(1281,721),(639,359)]:
        x,y=[im[:h,:w].copy() for im in (a,b)]
        for m,g in dev.items():
            u=pair(g,x,y,4)
            if m=='base':ref=u
            if m=='neutral':assert np.array_equal(u,ref)
            assert np.array_equal(pair(g,x,x,2)[0],x)
            assert np.array_equal(pair(g,x,y,2)[0],u[1])
            print(card,w,m,np.count_nonzero(u!=ref),flush=True)

if __name__=='__main__':
    work=Path(sys.argv[1])
    for card in (1,0):
        with methods(work,card,[*NAMES,'neutral']) as dev:smoke(work,card,dev)
