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
