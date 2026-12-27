from pathlib import Path
import csv,sys,os,ctypes as ct,cv2 as cv,numpy as np
from contextlib import ExitStack,contextmanager
from experiments.side11.bench import rgba
from frayxel.gpu import D3D11
from experiments.texture_check import run as library
from experiments.effects.check import windows
from experiments.stroke.timing import pairs
from experiments.game_library.seen import lookup
cv.setNumThreads(2)
D=Path(__file__).resolve().parent
T=D.parent
SDK=T/'frayxel-check084/sdk/Release'
SRC=Path('frayxel/midpoint.hlsl').resolve()
assert SRC.read_bytes()==(SDK/'midpoint.hlsl').read_bytes()
def read(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def shader(name):
    s=SRC.read_text(encoding='utf8')
    old='''    a.rgb = lerp(a.rgb, fromA, errA < 1 ? support : 0);
    b.rgb = lerp(b.rgb, fromB, errB < 1 ? support : 0);'''
    if name=='base':return s
    codes={
    'valid':'''    a.rgb = lerp(a.rgb, fromA, (a.f1.w > 0 || outside(a.opposite)) ? 0 : support);
    b.rgb = lerp(b.rgb, fromB, (b.f1.w > 0 || outside(b.opposite)) ? 0 : support);''',
    'fade':'''    a.rgb = lerp(a.rgb, fromA, support * saturate(4 * (1 - errA)));
    b.rgb = lerp(b.rgb, fromB, support * saturate(4 * (1 - errB)));''',
    'sym':'''    float k = support * min(PHASE.x, PHASE.y);
    a.rgb = lerp(a.rgb, fromA, errA < 1 ? k / PHASE.y : 0);
    b.rgb = lerp(b.rgb, fromB, errB < 1 ? k / PHASE.x : 0);''',
    'zero':'''    if (all(motion(p,false) == 0) && all(motion(p,true) == 0)) support = 0;
'''+old}
    if name=='zero':
        s=s.replace('Candidate b, float delta) {','Candidate b, float delta, uint2 p) {').replace('repairPair(a, b, 0);','repairPair(a, b, 0, p);').replace('repairPair(a, b, difference(left, right));','repairPair(a, b, difference(left, right), p);')
    assert s.count(old)==1
    return s.replace(old,'#ifdef FX_HDR\n'+old+'\n#else\n'+codes[name]+'\n#endif')
@contextmanager
def devices(card,names,embedded=False):
    with ExitStack() as stack:
        dev={}
        for m in names:
            if m=='base':dll=SDK/'frayxel_gpu.dll'
            elif embedded:dll=D/m/'Release/frayxel_gpu.dll'
            else:dll=T/'frayxel-edge084/build/Release/probe.dll'
            os.environ['FRAYXEL_DLL']=str(dll)
            g=stack.enter_context(D3D11(adapter=card,shader=dll.parent/'midpoint.hlsl' if embedded else None))
            assert g.embedded_shaders
            if m!='base' and not embedded:
                f=D/(m+'.hlsl')
                f.write_text(shader(m),encoding='utf8')
                swap=g.lib.fxSwapCompose
                swap.argtypes=[ct.c_void_p,ct.c_wchar_p]
                if swap(g.handle,str(f)):raise RuntimeError(g.lib.fxLastError())
            dev[m]=g
        yield dev
def render(g,a,b,n):
    buf=np.empty((n-1,*a.shape),np.uint8)
    rgba(g,a,b,n,buf)
    return buf
def test(dev):
    a=np.full((256,256,4),(97,0,0,255),np.uint8)
    b=a.copy()
    b[96:160,96:128]=[0,0,254,255]
    b[96:160,128:160]=[0,0,255,255]
    for m,g in dev.items():
        out=render(g,a,b,6)
        print(m,out[:,128,127:129,2].tolist(),flush=True)
def mainset():
    plan=read(Path('experiments/texture_check/results/plan.csv'))
    for p,r,mode in library.clips():
        c=r['id']
        starts=sorted(int(x['window']) for x in plan if x['stage']=='main' and x['clip']==c)
        assert len(starts)==2
        for start,seq in library.read(p,mode,starts):
            yield c,r['game'].split('/')[0],start,seq,lookup(r,start,start+32)
def effects():
    for r,v in windows(T/'frayxel-game-library'):
        yield r,[cv.cvtColor(z,cv.COLOR_RGB2RGBA) for z in v]
def screen():
    with devices(1,['base','valid','fade','sym','zero']) as dev,(D/'screen.csv').open('w',newline='') as f:
        test(dev)
        log=csv.writer(f)
        log.writerow('clip start n slot version refSSE SSE refL1 L1 changed diff32'.split())
        def compare(c,k,s):
            n=len(s)-1
            base=render(dev['base'],s[0],s[-1],n)
            for m in list(dev)[1:]:
                v=render(dev[m],s[0],s[-1],n)
                for i,(gt,o,u) in enumerate(zip(s[1:-1],base,v),1):
                    e=cv.absdiff(o,u)
                    log.writerow([c,k,n,i,m,*[round(cv.norm(x,gt,t)) for t in (cv.NORM_L2SQR,cv.NORM_L1) for x in (o,u)],cv.countNonZero(e.reshape(e.shape[0],-1)),np.count_nonzero(e>32)])
        for r,v in effects():compare(r['clip'],r['start'],v)
        for c,name,k,v,_ in mainset():
            print(c,k,flush=True)
            for n in [4,6]:compare(c,k,v[:n+1])
            f.flush()
if __name__=='__main__':screen()
