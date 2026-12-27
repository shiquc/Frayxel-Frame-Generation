from pathlib import Path
import sys,csv
sys.path.insert(0,str(Path(__file__).resolve().parent))
from probe import *
from run import synthetic
from contextlib import ExitStack
KEYS='GLRU VCPX'.replace(' ','')
assert list(GROUPS)[5:7]==['square','chain']
groups=np.array([[KEYS.index(z) for z in mode]+[-1]*(4-len(mode)) for mode in GROUPS.values()],'i')
dll.evaluate.argtypes=[pp,pp,ip,ip,pp,ip,pp,ip,pp,pp,pp,pp,pp,pp]
dll.evaluate.restype=None
def evaluate(families,base,gt,boxes,render=False):
    h,w=gt.shape[:2]
    assert base.flags.c_contiguous and gt.flags.c_contiguous
    zones=np.array(list(boxes.values()),'i')
    result=np.zeros((len(zones),len(GROUPS),16),'i8')
    sizes=np.array([len(e[0]) for e in families],'i')
    arrays=[np.array([ar.ctypes.data for ar in t],np.uintp) for t in zip(*families)]
    for pos,rgb,cost in families:
        assert all(r.flags.c_contiguous and r.dtype==np.int32 for r in (pos,rgb,cost))
        assert len(pos)==len(rgb)==len(cost)
        assert not len(pos) or (pos.min()>=0 and pos.max()<w*h)
    images=np.stack([base,base]) if render else None
    ptr=lambda a:a.ctypes.data
    dll.evaluate(ptr(base),ptr(gt),w,h,ptr(zones),len(zones),ptr(groups),len(groups),ptr(sizes),*map(ptr,arrays),ptr(result),ptr(images) if render else None)
    assert (result[:,:,4]>=result[:,:,13]).all() and (result[:,:,4]>=result[:,:,7]).all()
    assert (result[:,6,4]-result[:,5,4]==result[:,6,14]-result[:,6,15]).all()
    assert (result[:,6,4]>=result[:,1,4]).all()
    return result,images
def split_edges():
    for seed in (41,52,63):
        for speed in (8,20):
            rng=np.random.default_rng(seed)
            tex=[cv.resize(rng.integers(10,245,(90,160,3),dtype='u1'),(640,360)) for _ in range(3)]
            y,x=np.indices((360,640))
            seq=[];labs=[]
            for i in range(5):
                # A leaning textured rail crosses a depth discontinuity, different background velocity on each side.
                bg=np.where((x<320+3*i)[...,None],np.roll(tex[0],3*i,axis=1),np.roll(tex[1],-5*i,axis=1))
                fg=(abs(x-(320-2*speed+(y-180)//5+speed*i))<4)&(y>=70)&(y<290)
                seq.append(np.where(fg[...,None],np.roll(tex[2],i*speed,axis=1),bg))
                labs.append(fg)
            yield 'split',str(seed),speed,seq,labs
def batches(part,count,smoke):
    if part==0:
        yield from synthetic()
        yield from split_edges()
    folder=D.parent/'frayxel-tiny-choice-075'
    records=[r for r in read(folder/'manifest-1.csv') if r['split']!='train']
    records.sort(key=lambda r:(r['clip'],int(r['start']),int(r['n'])) not in FOCUS)
    for r in records[part::count]:
        c,k,n=r['clip'],int(r['start']),int(r['n'])
        if smoke and (c,k,n) not in FOCUS:continue
        with np.load(folder/'1'/f'{c}_{k}_{n}.npz') as z:
            seq=z['frames']
            assert sum(round(cv.norm(a,b,cv.NORM_L2SQR)) for a,b in zip(seq[1:-1],z['base']))==int(r['sse'])
        yield r['split'],c,k,seq,None
def one(g,card,rec,log,dst,reference):
    group,c,k,seq,masks=rec
    n=len(seq)-1;a=seq[0];b=seq[-1];h,w=a.shape[:2]
    prefix=[group,c,k,n,card]
    base,grid=gpu(a,b,n,g)
    boxes={'all':(0,0,w,h),**FOCUS.get((c,k,n),{})}
    t0=time.perf_counter()
    p=paths_for(a,b) if np.max(grid)<16000 else None
    t1=time.perf_counter()
    if p is not None:
        x,y=p[:2];prop=proposals(p,grid)
        assert tuple(prop)==tuple(KEYS)
        if masks is not None:
            z=masks[0][y,x]
            hits={m:((v[z,0]-4*k)**2+v[z,1]**2)<=4 for m,v in prop.items()}
            for name,m in GROUPS.items():
                log['motion'].writerow([*prefix,name,masks[0].sum(),z.sum(),np.logical_or.reduce([hits[q] for q in m]).sum()])
        rows=[transport(a,b,x,y,v) for v in prop.values()]
    else:
        rows=[(np.empty(0,'i'),np.empty(0,'i'),np.empty((0,2),'i'),np.empty((0,3),'i'),np.empty((0,3),'i'),np.empty(0,'i'))]*8
    t2=time.perf_counter()
    for j,gt in enumerate(seq[1:-1],1):
        families=[project(tr,j/n,w) for tr in rows]
        scores,images=evaluate(families,base[j-1],gt,boxes,card==1 and len(boxes)>1)
        if group!='split':
            assert scores[0,0,0]==reference[(group,c,k,card,n,j)],(prefix,j,scores[0,0,0])
        for i,(label,(xx,yy,rw,rh)) in enumerate(boxes.items()):
            for u,variant in enumerate(GROUPS):
                log['scores'].writerow([*prefix,j,label,variant,rw*rh,*scores[i,u]])
            if images is not None and i>0:
                box=np.s_[yy:yy+rh,xx:xx+rw]
                for z in range(2):
                    r=images[z][box];err=round(cv.norm(r,gt[box],cv.NORM_L2SQR))
                    assert err==scores[i,5+z,0]-scores[i,5+z,7]
                panels=[cv.cvtColor(v[box],cv.COLOR_RGB2RGBA) for v in (gt,base[j-1],*images)]
                save(dst,f'{label}-{j}',panels,2)
    t3=time.perf_counter()
    log['times'].writerow([*prefix,0 if p is None else len(x),0 if p is None else len(p[3]),round((t1-t0)*1000,2),round((t2-t1)*1000,2),round((t3-t2)*1000,2)])
    print(*prefix,round(t3-t0,3),flush=True)
def main():
    output,part,count,adapter=sys.argv[1:5];part=int(part);count=int(count);card=int(adapter)
    dst=D/output/f'{card}-{part}'
    dst.mkdir(parents=True)
    old=read(D.parent/'frayxel-matte084/final/frames.csv')
    reference={(r['group'],r['clip'],int(r['start']),int(r['card']),int(r['n']),int(r['slot'])):int(r['sse']) for r in old if r['method']=='base'}
    with ExitStack() as stack:
        def table(k,h):
            f=stack.enter_context((dst/(k+'.csv')).open('x',newline='',buffering=1))
            z=csv.writer(f);z.writerow(('group clip start n card '+h).split());return z
        log=dict(scores=table('scores','slot zone method pixels base bad covered covered_sse gain improved forced blind fixes harms wins losses changed block unique_chain unique_square'),
            motion=table('motion','method total supported exact2'),times=table('times','samples anchors search_ms transport_ms eval_ms'))
        g=stack.enter_context(device(card));print(g.adapter,flush=True)
        for rec in batches(part,count,output=='smoke' or card==0):
            one(g,card,rec,log,dst,reference)
        print('finished',flush=True)
if __name__=='__main__':main()
