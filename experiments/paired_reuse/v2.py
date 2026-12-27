from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from check import *
from experiments.native_luma.check import Reader
from tempfile import TemporaryDirectory
def selected():
    for tag,a,b in stress():
        yield tag,a,b
    for tag,a,b in sources():yield tag,a,b
    picks={'command-and-conquer':[116],'21':[142,434],'5':[59],'adapt-g316860':[321],'9':[434]}
    for path,r,mode in library.clips():
        if r['id'] in picks:
            for k,v in library.read(path,mode,picks[r['id']]):yield r['id']+'_'+str(k),v[0],v[6]
def main(ver):
    examples=list(selected())
    assert len(examples)==16
    with (D/(ver+'_v2.csv')).open('x',newline='',buffering=1) as f:
        log=csv.writer(f)
        log.writerow('card api profile scene n slot changed max baseCRC testCRC'.split())
        for card in (1,0):
            for api in ('d3d11','d3d12','vk'):
                for method,profile,mode in [('std','standard',0),('candidate','balanced',0),('std','performance',3)]:
                    print(card,api,profile,flush=True)
                    with ExitStack() as stack:
                        dev=[Reader(stack,host/'final-host',Path(stack.enter_context(TemporaryDirectory(dir=D))),api,card,method) for host in (T/'frayxel-check084',D/ver)]
                        for tag,a,b in examples:
                            if mode==3 and tag not in ('odd','gow','pulse'):continue
                            for n in ([6] if mode==3 else [4,5,6]):
                                x,y=[g.render(a,b,n,mode) for g in dev]
                                for j,(o,u) in enumerate(zip(x,y),1):
                                    diff=cv.absdiff(o,u)
                                    ch=cv.countNonZero(diff.view('i4'))
                                    log.writerow([card,api,profile,tag,n,j,ch,int(diff.max()),zlib.crc32(o),zlib.crc32(u)])
                            if tag=='odd' and method=='std' and mode==0:
                                def hdr(im,t):
                                    if t==2:return (im.astype(np.float32)/64-0.4).astype(np.float16)
                                    z=im.astype(np.uint32)*4
                                    return (z[:,:,0]+(z[:,:,1]<<10)+(z[:,:,2]<<20)+(3<<30))[:,:,None]
                                for t in (1,2):
                                    x,y=[g.render(hdr(a,t),hdr(b,t),6,t) for g in dev]
                                    for j,(o,u) in enumerate(zip(x,y),1):
                                        assert np.array_equal(o.view('u1'),u.view('u1'))
                                        log.writerow([card,api,['','HDR10','scRGB'][t],tag,6,j,0,0,zlib.crc32(o),zlib.crc32(u)])
    print('complete')
if __name__=='__main__':main(sys.argv[1])
