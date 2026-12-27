from pathlib import Path
import csv,sys,os
D=Path(__file__).resolve().parent;T=D.parent
sys.path.insert(0,str(D))
from merge import *
from contextlib import ExitStack
from experiments.coverage.diagnose import flow_grid,scene
from frayxel.gpu import D3D11
from frayxel.sequences import contours,contour_counts
from experiments.side11.bench import rgba
from experiments.motion_regions.check import FOCUS
from experiments.stroke.check import save
SDK=T/'frayxel-check084/sdk/Release'
assert Path('frayxel/midpoint.hlsl').read_bytes()==(SDK/'midpoint.hlsl').read_bytes()
def read(path):
    with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def synthetic():
    for seed in [12,23,34]:
        for speed in [8,20]:
            seq,labs=scene(seed,-3,speed)
            mask=[p==2 for p in labs]
            yield 'thin',str(seed),speed,seq,mask
            # Known coverage object: textured colors, variable edge coverage on a moving textured background.
            rng=np.random.default_rng(seed)
            bg=cv.resize(rng.integers(10,245,(90,160,3),dtype='u1'),(640,360))
            line=cv.resize(rng.integers(100,245,(56,3,3),dtype='u1'),(8,220))
            seq=[]
            for i in range(5):
                x=i*speed+420
                frame=np.roll(bg,-3*i,axis=1)
                opacity=np.array([.32,.65,.8,.8,.8,.8,.65,.32],'f')[None,:,None]
                frame[70:290,x:x+8]=np.rint(line*opacity+frame[70:290,x:x+8]*(1-opacity))
                seq.append(frame)
            yield 'alpha',str(seed),speed,seq,mask
    for tag in ('still','pan','cut','bar'):
        seq=[]
        for i in range(5):
            img=np.roll(bg,-6*i if tag in ('pan','bar') else 0,axis=1)
            if tag=='bar':img[20:25,90:540]=[242,241,247]
            if tag=='cut':img.fill(0 if i<=2 else 255)
            seq.append(img)
        yield 'check',tag,0,seq,None
def inputs(smoke):
    yield from synthetic()
    root=T/'frayxel-tiny-choice-075'
    for r in read(root/'manifest-1.csv'):
        if r['split']=='train':continue
        c,k,n=r['clip'],int(r['start']),int(r['n'])
        if smoke and (c,k,n) not in FOCUS and (c,k,n)!=('7',200,4):continue
        with np.load(root/'1'/f'{c}_{k}_{n}.npz') as z:
            s=z['frames']
            assert sum(round(cv.norm(a,b,cv.NORM_L2SQR)) for a,b in zip(s[1:-1],z['base']))==int(r['sse'])
        yield r['split'],c,k,s,None
def evaluate(seq,base,out,mask,boxes,meta,key,log,cache,folder):
    scope,clip,start,card=key;n=len(seq)-1
    data={'base':base,**out}
    prior={k:None for k in data}
    for j,gt in enumerate(seq[1:-1]):
        ref=contours(gt);old=base[j];e=maximum(old,gt)
        metrics0=None
        for tag,frames in data.items():
            pred=frames[j]
            delta=maximum(old,pred)
            change=cv.countNonZero(delta)
            err=maximum(gt,pred) if change else e
            if tag=='base' or change:
                extra,missing,_=contour_counts(pred,ref)
                residual=cv.subtract(pred,gt,dtype=cv.CV_16S)
                metrics=[round(cv.norm(residual,cv.NORM_L2SQR)),round(cv.norm(residual,cv.NORM_L1)),int((err>32).sum()),extra,missing]
                if tag=='base':metrics0=metrics;res0=residual
            else:metrics=metrics0;residual=res0
            temp=round(cv.norm(residual,prior[tag],cv.NORM_L1)) if j else metrics[1]
            if j==n-2:temp+=metrics[1]
            prior[tag]=residual
            fix=int(((e>32)&(err<=16)).sum());harm=int(((err>32)&(e<=16)).sum())
            row=[*key,n,j+1,tag]
            log['frames'].writerow([*row,e.size,*metrics,temp,change,fix,harm])
            zones={k:np.s_[y:y+h,x:x+w] for k,(x,y,w,h) in boxes.items()}
            if mask is not None:
                zones.update(strip=mask[j+1],outside=~mask[j+1],old=(mask[0]|mask[-1])&~mask[j+1])
            for name,roi in zones.items():
                log['zones'].writerow([*row,name,round(cv.norm(residual[roi],cv.NORM_L2SQR)),round(cv.norm(residual[roi],cv.NORM_L1)),int((err[roi]>32).sum()),int((delta[roi]>0).sum())])
            if tag!='seam' or card!=1 or not change:continue
            area=cv.boxFilter(err.astype('f')-e,-1,(48,32),normalize=False,borderType=cv.BORDER_CONSTANT)
            lo,hi,p1,p2=cv.minMaxLoc(area)
            for label,(x,y),gain in [('win',p1,-lo),('loss',p2,hi)]:
                name=f'{scope}_{label}'
                if gain<=cache.get(name,0):continue
                cache[name]=gain
                xx=max(0,min(x-56,e.shape[1]-112));yy=max(0,min(y-40,e.shape[0]-80))
                box=np.s_[yy:yy+80,xx:xx+112]
                panels=[cv.cvtColor(a[box],cv.COLOR_RGB2RGBA) for a in (seq[0],gt,old,out['matte'][j],pred,seq[-1])]
                save(folder,name,panels,2)
                log['crops'].writerow([*row,name,xx,yy,gain])
def run():
    dst=D/sys.argv[1];dst.mkdir()
    smoke='smoke' in sys.argv
    cache={}
    with ExitStack() as st:
        def table(k,h):
            f=st.enter_context((dst/(k+'.csv')).open('x',newline='',buffering=1));w=csv.writer(f);w.writerow(h.split());return w
        head='group clip start card n slot method '
        logs=dict(frames=table('frames',head+'pixels sse l1 bad extra missing temporal changed fix harm'),zones=table('zones',head+'roi sse l1 bad changed'),crops=table('crops',head+'name x y gain'))
        meta=table('pairs','group clip start card n gpu_ms sites ray usable cut cut_ray prep_ms cut_ms apply_ms')
        dev={}
        for card in ([1] if smoke else [1,0]):
            dev[card]=[]
            for dll in ('frayxel_gpu','frayxel_flow_probe'):
                os.environ['FRAYXEL_DLL']=str(SDK/(dll+'.dll'))
                g=st.enter_context(D3D11(adapter=card));assert g.embedded_shaders
                dev[card].append(g)
            print(card,g.adapter,flush=True)
        for it,(scope,clip,start,seq,mask) in enumerate(inputs(smoke)):
            n=len(seq)-1
            a,b=[cv.cvtColor(x,cv.COLOR_RGB2RGBA) for x in (seq[0],seq[-1])]
            for card,(g,probe) in dev.items():
                tmp=np.empty((n-1,*a.shape),'u1')
                ms=sum(rgba(g,a,b,n,tmp));base=np.ascontiguousarray(tmp[...,:3])
                rgba(probe,a,b,n,tmp);assert np.array_equal(tmp[...,:3],base)
                grid=flow_grid(probe,a.shape,0)
                out,profile=process(seq[0],seq[-1],grid,base)
                key=scope,clip,start,card
                meta.writerow([*key,n,ms,*profile])
                if smoke or it%5==0:print(it,scope,clip,start,n,card,profile[:5],round(sum(profile[5:])),flush=True)
                evaluate(seq,base,out,mask,FOCUS.get((clip,start,n),{}),meta,key,logs,cache,dst)
        print('finished',it+1,flush=True)
if __name__=='__main__':run()
