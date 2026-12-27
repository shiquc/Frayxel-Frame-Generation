from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from run import *
import matte,inspect
def trace():
    os.environ['FRAYXEL_DLL']=str(SDK/'frayxel_flow_probe.dll')
    with D3D11(adapter=1) as g:
        for (clip,start,n),boxes in FOCUS.items():
            with np.load(T/'frayxel-tiny-choice-075'/'1'/f'{clip}_{start}_{n}.npz') as z:seq=z['frames']
            a,b=[cv.cvtColor(x,cv.COLOR_RGB2RGBA) for x in (seq[0],seq[-1])]
            tmp=np.empty((n-1,*a.shape),'u1')
            rgba(g,a,b,n,tmp)
            grid=flow_grid(g,a.shape,0)
            print(clip,start,n,boxes)
            def count(stage,x,y,d,ok):
                if ok is not None:x,y,d=x[ok],y[ok],d[ok]
                hits={name:np.zeros(3,dtype='i8') for name in boxes}
                for t in np.arange(1,n)/n:
                    px=x+np.rint(t*d[:,0]);py=y+np.rint(t*d[:,1])
                    for name,(i,j,w,h) in boxes.items():
                        q=(i<=px)&(px<i+w)&(j<=py)&(py<j+h)
                        u=px[q].astype(int);v=py[q].astype(int);s=round(t*n)
                        gt=seq[s,v,u].astype('i')
                        err0=((tmp[s-1,v,u,:3].astype('i')-gt)**2).sum(1)
                        val=np.rint(seq[0,y[q],x[q]].astype('f')*(1-t)+seq[-1,y[q]+d[q,1],x[q]+d[q,0]].astype('f')*t).astype('i')
                        err1=((val-gt)**2).sum(1)
                        diff=err0-err1
                        best=np.zeros(w*h,'i')
                        np.maximum.at(best,(v-j)*w+u-i,diff)
                        hits[name]+=[q.sum(),(best>0).sum(),best.sum()]
                print(stage,len(x)*(n-1),{k:v.tolist() for k,v in hits.items()})
            def watch(frame,event,arg):
                if event!='line':return watch
                f=frame.f_code.co_name
                if f not in ('matches','fit_tracks'):return watch
                src=lines[frame.f_lineno-1].strip()
                v=frame.f_locals
                if src.startswith('if not xs:'):
                    tiles=sorted(v['tiles'],reverse=True)
                    print('tiles',len(tiles),'selected',min(len(tiles),144))
                if src.startswith('keep=(speed'):
                    rel=v['speed']>=4
                    consistent=norm(v['fa']-v['fb'])<=np.minimum(6,2+.08*v['speed'])
                    for name,q in [('raw',None),('rel',rel),('consistent',consistent),('joint',rel&consistent)]:
                        count(name,v['x'],v['y'],v['d'],q)
                if src.startswith(('if not keep.any','mask=np.zeros','ids=yy*w','if not ok.any')):
                    which=None if src.startswith('keep=') else v['keep' if f=='matches' else 'ok']
                    count(src.split('(')[0],v['x'],v['y'],v['d'],which)
                return watch
            lines=inspect.getsource(matte).splitlines()
            sys.settrace(watch)
            try:tr=fit_tracks(seq[0],seq[-1],grid)
            finally:sys.settrace(None)
            for name,(i,j,w,h) in boxes.items():
                roi=np.s_[:,j:j+h,i:i+w,:3]
                err=abs(tmp[roi].astype('i')-seq[1:-1][roi].astype('i'))
                print(name, 'baseline bad pixels',int((err.max(-1)>32).sum()),'/',err.size//3,'SSE',(err*err).sum())
trace()
