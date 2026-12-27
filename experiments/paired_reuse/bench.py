import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from check import *
def suite():
    regular={k:(a,b) for k,a,b in sources()}
    extra={}
    picks={'command-and-conquer':[116],'21':[142,434]}
    for path,rec,mode in library.clips():
        c=rec['id']
        if c in picks:
            for k,v in library.read(path,mode,picks[c]):
                extra[c+'_'+str(k)]=(v[0],v[6])
        if len(extra)==3:break
    assert len(extra)==3
    a,b=regular['hunter']
    extra['pulse']=(a,np.bitwise_xor(a,np.array([0,0,1,0],np.uint8)))
    extra['repeat']=(a,a)
    extra['cut']=(np.full_like(a,[0,0,0,255]),np.full_like(a,255))
    return regular,extra
def bench(target):
    regular,extra=suite()
    plans=[('main',k,n,a,b) for k,(a,b) in regular.items() for n in (4,5,6)]
    plans+=[('mixed',k,6,a,b) for k,(a,b) in regular.items()]
    plans+=[('control','hunter',2,*regular['hunter'])]
    plans+=[('selected' if '_' in k else 'control',k,6,a,b) for k,(a,b) in extra.items()]
    with (D/(target+'_time.csv')).open('x',newline='',buffering=1) as f:
        out=csv.writer(f)
        out.writerow('card group scene width height n run rep first method flow fusion total crc'.split())
        for card in (1,0):
            with devices(card,['base',target],True) as ds:
                assert ds['base'].lib._handle!=ds[target].lib._handle
                print(card,ds['base'].adapter,flush=True)
                for run in (0,1):
                    for group,k,n,a,b in plans[::1-2*run]:
                        for gpu in ds.values():
                            assert not gpu.lib.fxSetLumaMode(gpu.handle,2 if group=='mixed' else 0)
                        buf=np.empty((n-1,*a.shape),np.uint8)
                        expect={v:zlib.crc32(render(g,a,b,n)) for v,g in ds.items()}
                        totals={v:[] for v in ds}
                        for i in range(-6,20):
                            order=list(ds)[::1-2*((i+run)%2)]
                            for v in order:
                                x,y=rgba(ds[v],a,b,n,buf)
                                assert x>0 and y>0
                                if i in (-1,0,9,19):assert zlib.crc32(buf)==expect[v],(card,k,n,i,v)
                                if i>=0:
                                    out.writerow([card,group,k,a.shape[1],a.shape[0],n,run,i,order[0],v,x,y,x+y,expect[v]])
                                    totals[v].append(x+y)
                        med=[np.median(v) for v in totals.values()]
                        print(card,run,group,k,n,np.round(med,4),round(100*(med[1]/med[0]-1),2),flush=True)
if __name__=='__main__':bench(sys.argv[1])
