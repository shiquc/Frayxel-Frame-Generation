from pathlib import Path
import sys,os,time
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D),str(D.parent/'frayxel-matte084')]
from bank import *
from run import FOCUS,SDK,flow_grid,rgba,D3D11,read,inputs,save
def load_seq(c,k,n):
    with np.load(D.parent/'frayxel-tiny-choice-075'/'1'/f'{c}_{k}_{n}.npz') as z:return z['frames']
def gpu(a,b,n,g):
    tmp=np.empty((n-1,*a.shape[:2],4),'u1')
    rgba(g,cv.cvtColor(a,cv.COLOR_RGB2RGBA),cv.cvtColor(b,cv.COLOR_RGB2RGBA),n,tmp)
    return np.ascontiguousarray(tmp[...,:3]),flow_grid(g,a.shape,0)
def device(card):
    os.environ['FRAYXEL_DLL']=str(SDK/'frayxel_flow_probe.dll')
    return D3D11(adapter=card)
if __name__=='__main__':
    with device(1) as g:
        for c,k,n in FOCUS:
            seq=load_seq(c,k,n)
            a,b=seq[0],seq[-1]
            base,grid=gpu(a,b,n,g)
            t=time.perf_counter()
            p=paths_for(a,b)
            t1=time.perf_counter()
            prop=proposals(p,grid)
            print(c,k,n,len(p[0]),len(p[3]),p[5][:,3].mean(),round(t1-t,3),round(time.perf_counter()-t1,3),flush=True)
