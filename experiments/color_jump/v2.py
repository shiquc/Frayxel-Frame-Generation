import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
from experiments.native_luma.check import Reader
from tempfile import TemporaryDirectory
def cases2():
    a=np.full((256,256,4),(97,0,0,255),np.uint8)
    b=a.copy();b[96:160,96:128]=[0,0,254,255];b[96:160,128:160]=[0,0,255,255]
    for n in range(2,7):yield 'ramp',0,n,[a]+[None]*(n-1)+[b]
    for p,r,m in library.clips():
        c=r['id']
        if c not in ('5','12','20','4'):continue
        k={'5':164,'12':134,'20':59,'4':209}[c]
        seq=next(library.read(p,m,[k]))[1]
        for n in (4,6):yield c,k,n,seq[:n+1]
    for tag,(a,b) in pairs(T):
        if tag!='hunter':continue
        a=np.ascontiguousarray(a[:217,:385])
        yield 'still',0,6,[a]*7
        yield 'odd',0,6,[a]+[None]*5+[np.ascontiguousarray(b[:217,:385])]
        yield 'cut',0,6,[np.full_like(a,[0,0,0,255])]+[None]*5+[np.full_like(a,255)]
def main():
    cases=list(cases2())
    with (D/'v2.csv').open('x',newline='',buffering=1) as f:
        log=csv.writer(f)
        log.writerow('card api profile clip start rate slot original_gap valid_gap changes maxchange ref_sse valid_sse'.split())
        for card in (1,0):
            for api in ('d3d11','d3d12','vk'):
                for variant,tag,mode in [('std','std',0),('candidate','balanced',0),('std','performance',3)]:
                    print(card,api,tag,flush=True)
                    with ExitStack() as stack:
                        g=[Reader(stack,host/'final-host',Path(stack.enter_context(TemporaryDirectory())),api,card,variant) for host in (T/'frayxel-check084',D/'valid')]
                        for c,k,n,s in cases:
                            a,b=s[0],s[-1]
                            vs=[z.render(a,b,n,mode) for z in g]
                            for j,(o,u) in enumerate(zip(*vs),1):
                                diff=cv.absdiff(o,u)
                                gap=lambda q:abs(int(q[128,127,2])-int(q[128,128,2])) if c=='ramp' else ''
                                vals=[round(cv.norm(z,s[j],cv.NORM_L2SQR)) if s[j] is not None else '' for z in (o,u)]
                                log.writerow([card,api,tag,c,k,n,j,gap(o),gap(u),np.count_nonzero(diff.view('u4')),int(diff.max()),*vals])
                                if c=='ramp':assert gap(u)<=1
                                if c in ('still','cut'):assert np.array_equal(o,u) and np.array_equal(u,a if j*2<=n else b)
                            if c=='odd' and tag!='performance':
                                for imode in (1,2):
                                    def hdr(x):
                                        if imode==2:return (x.astype(np.float32)/64-0.4).astype(np.float16)
                                        y=x.astype(np.uint32)*4
                                        return (y[:,:,0]+(y[:,:,1]<<10)+(y[:,:,2]<<20)+(3<<30))[:,:,None]
                                    o,u=[z.render(hdr(a),hdr(b),6,imode) for z in g]
                                    assert np.array_equal(o.view('u1'),u.view('u1'))
                                    print('hdr',imode,'equal',flush=True)
if __name__=='__main__':main()
