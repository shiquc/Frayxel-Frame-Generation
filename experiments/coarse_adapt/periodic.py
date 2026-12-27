"""Additional stress test: patterned surfaces with a unique moving texture underneath."""
from experiments.coarse_adapt.blind import *
def scenes():
    for period in [36,60,96]:
        rng=np.random.default_rng(8340+period)
        bg=cv.resize(rng.integers(0,256,(120,208),dtype=np.uint8),(1664,960))
        y,x=np.ogrid[:960,:1664]
        for motif in ['brick','fence']:
            if motif=='brick':
                mask=((x+((y//(period//2))%2)*(period//2))%period<4)|(y%(period//2)<4)
                img=np.where(mask,45,156)
            else:
                mask=((x+y//4)%period<period//4)
                img=np.where(mask,40,178)
            src=cv.cvtColor((img*.70+bg*.3).astype(np.uint8),cv.COLOR_GRAY2RGBA)
            for dx,dy in [(8,1),(16,0),(19,2),(-22,2),(28,4),(-30,-6),(4,16),(0,-22),
                          (32,12),(-36,16),(42,-20),(-48,24),(64,-12),(-72,8),(84,25),(90,-30)]:
                seq=[src[120+j*dy:840+j*dy,192+j*dx:1472+j*dx].copy() for j in range(-2,3)]
                yield motif,period,dx,dy,seq

def test_periodic(work):
    out=work/'blind'
    assert hashlib.sha256((work/'guard.hlsl').read_bytes()).hexdigest()==json.loads((out/'freeze.json').read_text())['shader']
    with ExitStack() as stack:
        dev={card:stack.enter_context(methods(work,card,NAMES)) for card in (1,0)}
        f=stack.enter_context((out/'periodic.csv').open('x',newline='',buffering=1))
        log=table(f,'clip center group n card method cut cells sse l1 edge temporal bad fix harm')
        for idx,(motif,period,dx,dy,s) in enumerate(scenes()):
            masks=[edge(t) for t in s[1:-1]]
            if idx%24==0:print(idx,flush=True)
            for card,d in dev.items():
                for m,g in d.items():
                    v=pair(g,s[0],s[4],4)
                    top=flow_grid(g,s[0].shape,5)
                    cut=int(top[0,0,0]>=16384)
                    if m=='base':
                        ref=v
                        orig=top
                        baseerr=[peak(r,x) for r,x in zip(s[1:-1],ref)]
                    cells=int((orig!=top).reshape(-1,2).any(1).sum())
                    if cut or not cells:assert np.array_equal(v,ref)
                    errs=[peak(r,x) for r,x in zip(s[1:-1],v)]
                    fix=sum(int(((x>32)&(y<=16)).sum()) for x,y in zip(baseerr,errs))
                    harm=sum(int(((y>32)&(x<=16)).sum()) for x,y in zip(baseerr,errs))
                    result=scores(s,v,masks)+[sum(int((y>32).sum()) for y in errs),fix,harm]
                    log.writerow([motif+str(period),f'{dx}_{dy}',motif,4,card,m,cut,cells,*result])

if __name__=='__main__':test_periodic(Path(sys.argv[1]))
