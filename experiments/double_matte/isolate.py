"""Same fixed placement and labels. Score added pixels and cleanup separately."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from run import *
def isolate():
    dst=D/'final'
    os.environ['FRAYXEL_DLL']=str(SDK/'frayxel_flow_probe.dll')
    with D3D11(adapter=1) as g,(dst/'isolate.csv').open('x',newline='',buffering=1) as f:
        log=csv.writer(f)
        log.writerow('group clip start n slot method area pixels sse l1 fix harm'.split())
        for it,(scope,clip,k,seq,mask) in enumerate(inputs(False)):
            n=len(seq)-1
            a,b=[cv.cvtColor(x,cv.COLOR_RGB2RGBA) for x in (seq[0],seq[-1])]
            tmp=np.empty((n-1,*a.shape),'u1')
            rgba(g,a,b,n,tmp)
            base=np.ascontiguousarray(tmp[...,:3])
            grid=flow_grid(g,a.shape,0)
            tr=fit_tracks(seq[0],seq[-1],grid) if np.max(grid)<16000 else None
            if tr is None:continue
            lt=prepare(seq[0],seq[-1],base,tr)
            x,y,d,cf,bg,A,B,X,Y,hard,ray,C,aa,ab,strength=tr
            valid=np.column_stack([r[5] for r in lt])
            diff=np.column_stack([peak(r[2]-r[4]) for r in lt])
            cut=seam(x,y,d,strength,ray,diff,valid,a.shape[1],a.shape[0])
            for tag,label in [('matte',valid),('seam',cut)]:
                out=place(tr,base,lt,label,'matte')
                for j,((px,py,old,plain,col,ok),gt,pred) in enumerate(zip(lt,seq[1:-1],out)):
                    args=scope,clip,k,n,j+1,tag
                    def score(area,a,b,c):
                        e=a.astype('i')-c
                        z=b.astype('i')-c
                        fix=((peak(e)>32)&(peak(z)<=16)).sum()
                        harm=((peak(z)>32)&(peak(e)<=16)).sum()
                        log.writerow([*args,area,len(a),(z*z-e*e).sum(),(abs(z)-abs(e)).sum(),fix,harm])
                    take=label[:,j]
                    cleanup=np.any(base[j]!=pred,axis=2)
                    cleanup[py[take],px[take]]=False
                    score('erase',base[j][cleanup],pred[cleanup],gt[cleanup])
                    for name,which in [('solid',take&~ray),('ray',take&ray)]:
                        r=(py[which],px[which])
                        score(name,base[j][r],pred[r],gt[r])
                        if name=='ray':score('vsplain',np.rint(plain[which]),pred[r],gt[r])
            if it%10==0:print(it,flush=True)
    print('finished',it+1,flush=True)
if __name__=='__main__':isolate()
