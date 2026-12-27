"""Compare three-level five-point matching, with identical search weights."""
from experiments.texture_pyramid.games import *
from experiments.texture_pyramid import probe as prior

DIR=Path(__file__).resolve().parent
NAMES=['base','lower','fp','u8']
FMT={'lower':1,'fp':16,'u8':8,'buildonly':2,'strata':8,'half4':8}
def code(m):
    if m=='lower':return prior.source('light')
    src=prior.source('neutral')
    detail=(prior.HERE/'detail.hlsl').read_text(encoding='utf-8-sig')
    src=edit(src,detail,(DIR/'pack.hlsl').read_text(encoding='utf-8-sig'))
    src=edit(src,'writeDetail(p,mean,uv);','preparePair(p,mean,uv);')
    if m in ('strata','half4'):
        a=src.index('        uint w,h;',src.index('void preparePair'))
        b=src.index('    } else {',a)
        four=(DIR/'four.hlsl').read_text(encoding='utf-8-sig')
        src=src[:a]+four+'\n'+src[b:]
        if m=='half4':src='#define HALF_INPUT 1\n'+src
    if m=='buildonly':return src
    return edit(src,'''            float2 a = luma.SampleLevel(linearClamp, p / size, 0);
            float2 b = luma.SampleLevel(linearClamp, (p + delta) / size, 0);
            cost += abs(a - b.yx);''','''            float4 a = combined.SampleLevel(linearClamp, p / size, 0);
            float4 b = combined.SampleLevel(linearClamp, (p + delta) / size, 0);
            cost += abs(a.xy - b.yx);
            if ((x==0 && (y==0 || abs(y)==2)) || (y==0 && abs(x)==2))
                cost += (max(size.x,size.y)>400 ? 0.91 : 1.75)*abs(a.zw-b.wz);''')

@contextmanager
def devices(work,card,names):
    with ExitStack() as stack:
        dev={}
        for m in names:
            stem='base' if m=='base' else 'probe'
            with patch.dict(os.environ,FRAYXEL_DLL=str(work/(stem+'.dll'))):
                g=stack.enter_context(D3D11(card,shader=work/(stem+'.hlsl')))
            assert g.embedded_shaders
            if m!='base':
                path=work/(m+'.hlsl')
                src=code(m)
                if path.exists():assert path.read_text(encoding='utf8')==src
                else:path.write_text(src,encoding='utf8')
                hook=g.lib.fxTextureTest
                hook.argtypes=[ct.c_void_p,ct.c_wchar_p,ct.c_int]
                if hook(g.handle,str(path),FMT[m]):raise RuntimeError(g.lib.fxLastError())
            dev[m]=g
            print(card,m,flush=True)
        yield dev

def check(work,card,dev):
    a,b=next(pairs(TMP))[1]
    for w,h in [(1920,1080),(1281,721),(639,359)]:
        x,y=[im[:h,:w].copy() for im in (a,b)]
        for m,g in dev.items():
            u=pair(g,x,y,4)
            if m=='base':ref=u
            if m=='buildonly':assert np.array_equal(ref,u)
            assert np.array_equal(pair(g,x,x,2)[0],x)
            assert np.array_equal(pair(g,x,y,2)[0],u[1])
            print(card,w,m,np.count_nonzero(u!=ref),flush=True)

if __name__=='__main__':
    work=Path(sys.argv[1])
    with ExitStack() as stack:
        dev={card:stack.enter_context(devices(work,card,[*NAMES,'buildonly'])) for card in [1,0]}
        for c,g in dev.items():check(work,c,g)
        timing(work,dev,[*NAMES,'buildonly'])
        games(work,{c:{m:g[m] for m in NAMES} for c,g in dev.items()})
