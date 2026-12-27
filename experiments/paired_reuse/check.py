from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
import lab
from itertools import islice
import zlib
cv.setNumThreads(1)
ver='guard' if __name__=='__main__' and 'guard' in sys.argv[1:] else 'reuse'
def meter(name):
    assert name=='meter'
    src=SRC.read_text(encoding='utf8')
    start=src.index('    PHASE = weights[30].yz;')
    end=src.index('\n}',start)
    cut=src.index('#ifdef FX_AUTO_CUT',src.index('void composeAt(uint2 id :'))
    # Classify cut, old early-exit, and additional early-exit pixels independently.
    code=src[:cut]+"""
    float4 v = atGrid(id);
    bool same = all(imageA[id].rgb == imageB[id].rgb);
    bool zero = all(v == 0);
    outputImage[id] = float4(zero && same, zero && !same, v.x >= CUT_MOTION, 1);
    mirroredImage[id] = float4(0,0,0,1);""" + src[end:]
    if ver=='guard':
        code=code.replace('zero && !same,','zero && !same && !nearWhite(imageA[id].rgb, imageB[id].rgb),')
    return code
lab.shader=meter
def stats(dev,a,b,n=3):
    m=render(dev,a,b,n)[0]
    z=m[:,:,1]!=0
    old=m[:,:,0]!=0
    cut=m[:,:,2]!=0
    h,w=z.shape
    # Count complete 16x4 dispatch groups which can now avoid the ordinary path entirely.
    def groups(u):
        return u[:h//4*4,:w//16*16].reshape(h//4,4,w//16,16).all(axis=(1,3)).sum()
    return [z.size,old.sum(),z.sum(),cut.sum(),w//16*(h//4),groups(old),groups(old|z)-groups(old)]
def sources():
    for tag,(a,b) in islice(pairs(T),4):
        yield tag,a,b
def stress():
    # Exposure change with constant luma structure, a colored endpoint ±1 LSB,
    # extreme R/B differences, white text on dark, and a full cut.
    y,x=np.indices((217,385))
    a=np.full((217,385,4),[75,100,135,255],np.uint8)
    a[:,:,:3]+=(5*((x//13+y//11)%6)).astype('u1')[:,:,None]
    b=a.copy();b[:,:,2]+=1
    yield 'noise',a,b
    yield 'same',a,a
    a=a.copy();b=b.copy()
    a[35:83,23:156,:3]=[250,251,254];b[35:83,23:156,:3]=[247,250,252]
    a[105:140,125:190,:3]=[97,0,0];b[105:140,125:190,:3]=[0,0,255]
    b[105:140,125:155,2]=254
    yield 'hud',a,b
    yield 'cut',np.full_like(a,[0,0,0,255]),np.full_like(a,255)
    a,b=next(sources())[1:]
    yield 'odd',np.ascontiguousarray(a[:217,:385]),np.ascontiguousarray(b[:217,:385])
    yield 'pulse',a,np.bitwise_xor(a,np.array([0,0,1,0],np.uint8))
def cases():
    for tag,a,b in stress():
        for n in (2,3,4,5,6):yield 'synthetic',tag,tag,0,n,a,b,None
    for tag,a,b in sources():yield 'timing',tag,tag,0,6,a,b,None
    for c,game,k,v,_ in mainset():
        print(c,game,k,flush=True)
        for n in (3,4,5,6):
            yield 'game',c,game,k,n,v[0],v[n],v[1:n]
if __name__=='__main__':
    with ExitStack() as stack:
        ds={i:stack.enter_context(devices(i,['base',ver],True)) for i in (1,0)}
        probe={i:stack.enter_context(devices(i,['meter']))['meter'] for i in ds}
        for i,d in ds.items():
            assert d['base'].lib._handle!=d[ver].lib._handle
            print(i,d['base'].adapter,flush=True)
        def table(name,cols):
            if ver=='guard':name='guard_'+name
            log=csv.writer(stack.enter_context((D/(name+'.csv')).open('x',encoding='utf8',newline='',buffering=1)))
            log.writerow(('group clip game start n card '+cols).split())
            return log
        q=table('frames','slot pixels changed max gt_sse_before gt_sse_after')
        counts=table('coverage','pixels old added cut groups old_groups added_groups')
        for group,c,name,k,n,a,b,ref in cases():
            for card,d in ds.items():
                info=[group,c,name,k,n,card]
                x,y=[render(g,a,b,n) for g in d.values()]
                if n>2:counts.writerow(info+stats(probe[card],a,b))
                for j,(o,u) in enumerate(zip(x,y),1):
                    diff=cv.absdiff(o,u)
                    ch=cv.countNonZero(diff.view('u4').view('i4'))
                    sse=['','']
                    if ch:
                        print('diff',info,j,ch,diff.max(),flush=True)
                        if ref is not None:sse=[round(cv.norm(v,ref[j-1],cv.NORM_L2SQR)) for v in (o,u)]
                    q.writerow(info+[j,len(o)*o.shape[1],ch,int(diff.max()),*sse])
        print('complete')
