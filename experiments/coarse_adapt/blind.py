"""Hold out new clips and disjoint windows, with no adaptation to scores."""
from experiments.coarse_adapt.holdout import *
from experiments.coarse_adapt.verify import scores, edge, draw
from experiments.coarse_adapt.report import paired, groups, total
from contextlib import ExitStack
from shutil import copyfile
import json

MORE={c:CLIPS[c] for c in ('v10035','p131371','p171636','s207921','w184403')}
PATHS={**FILES,**EXTRA,**MORE}
NAMES=['base','guard']
def choose(work):
    out=work/'blind'
    out.mkdir()
    sources=[]
    picks=[]
    ledger=load(LEDGER,'tested')
    known={r['sha256']:r for r in ledger}
    for folder in ['independent','blocks','extra_turns']:
        rows=load(work/folder,'scan')
        for source in load(work/folder,'sources'):
            name=source['clip']
            old=known.get(source['sha256'])
            kind='new' if old is None else 'old'
            pool=[r for r in rows if r['clip']==name]
            assert old is None or int(old['frames'])==int(source['frames'])
            print(name,len(pool),kind,flush=True)
            chosen=[]
            # Select on raw frames. Preserve disjointness across all tags.
            for tag,score,count in [
                ('turn',lambda r:float(r['score']),4),
                ('vertical',lambda r:abs(float(r['dy']))*float(r['support']),3),
                ('texture',lambda r:float(r['repeat']),2),
                ('other',lambda r:float(r['score']),1)]:
                added=0
                for r in sorted(pool,key=score,reverse=tag!='other'):
                    i=int(r['center'])
                    if any(abs(j-i)<(12 if int(source['frames'])<400 else 24) for j in chosen):continue
                    if old is not None and lookup(old,i-2,i+2)!='KNOWN_CLIP_UNCONFIRMED_RANGE':continue
                    chosen.append(i)
                    picks.append([name,i,kind,tag,*[r[k] for k in ('dx','dy','support','score','repeat')]])
                    added+=1
                    if added==count:break
            assert chosen
            sources.append([name,kind,old['id'] if old else 'adapt-'+name,*[source[k] for k in ('frames','width','height','fps','sha256')]])
    assert len(sources)==len(PATHS)==len(set(r[-1] for r in sources))
    save(out,'sources','clip kind id frames width height fps sha256',sources)
    save(out,'picks','clip center kind tag dx dy support score repeat',picks)
    assert (work/'guard.hlsl').read_text(encoding='utf8')==shader('guard')
    (out/'freeze.json').write_text(json.dumps({name:hashlib.sha256(path.read_bytes()).hexdigest() for name,path in [
        ('shader',work/'guard.hlsl'),('picks',out/'picks.csv'),('sources',out/'sources.csv')]},indent=2))

def frames(out):
    picks=load(out,'picks')
    for r in load(out,'sources'):
        c=r['clip']
        assert hashlib.sha256(PATHS[c].read_bytes()).hexdigest()==r['sha256']
        sel={int(t['center']):t['tag'] for t in picks if t['clip']==c}
        need={i+d for i in sel for d in range(-2,3)}
        cap=cv.VideoCapture(str(PATHS[c]))
        buf=[]
        try:
            for idx in range(max(need)+1):
                assert cap.grab()
                if idx not in need:continue
                ok,bgr=cap.retrieve()
                assert ok
                buf=buf[-4:]+[cv.cvtColor(bgr,cv.COLOR_BGR2RGBA)]
                if idx-2 in sel:yield c,idx-2,r['kind'],sel[idx-2],buf
        finally:cap.release()

def test(work):
    out=work/'blind'
    stamp=json.loads((out/'freeze.json').read_text())
    for k,file in [('shader',work/'guard.hlsl'),('picks',out/'picks.csv'),('sources',out/'sources.csv')]:
        assert stamp[k]==hashlib.sha256(file.read_bytes()).hexdigest()
    dst=out/'images'
    dst.mkdir()
    with ExitStack() as stack:
        dev={card:stack.enter_context(methods(work,card,NAMES)) for card in (1,0)}
        f=stack.enter_context((out/'quality.csv').open('x',newline='',buffering=1))
        log=table(f,'clip center group tag n card method cut cells sse l1 edge temporal bad fix harm')
        for idx,(c,i,kind,tag,buf) in enumerate(frames(out)):
            if idx%5==0:print(idx,c,i,flush=True)
            for n in (2,4):
                seq=buf[2-n//2:3+n//2]
                a,b=seq[0],seq[-1]
                masks=[edge(t) for t in seq[1:-1]]
                for card,gpu in dev.items():
                    for m,g in gpu.items():
                        pred=pair(g,a,b,n)
                        top=flow_grid(g,a.shape,5)
                        cut=int(top[0,0,0]>=16384)
                        if m=='base':
                            ref=pred
                            orig=top
                            baseerr=[peak(r,x) for r,x in zip(seq[1:-1],ref)]
                            baseline=scores(seq,pred,masks)+[sum(int((d>32).sum()) for d in baseerr),0,0]
                        cells=int((top!=orig).reshape(-1,2).any(1).sum())
                        if cut or not cells:
                            assert cells==0 and np.array_equal(pred,ref)
                            result=baseline
                        else:
                            errs=[peak(r,x) for r,x in zip(seq[1:-1],pred)]
                            fix=sum(int(((x>32)&(y<=16)).sum()) for x,y in zip(baseerr,errs))
                            harm=sum(int(((y>32)&(x<=16)).sum()) for x,y in zip(baseerr,errs))
                            result=scores(seq,pred,masks)+[sum(int((y>32).sum()) for y in errs),fix,harm]
                            if card==1:
                                draw(dst,(m,kind,c,i,n,'win' if result[0]<baseline[0] else 'loss'),seq,ref,pred)
                        log.writerow([c,i,kind,tag,n,card,m,cut,cells,*result])

def replay(work):
    # The corresponding spans are now registered, so replay the frozen list.
    out=work/'blind'
    out.mkdir()
    for name in ['freeze.json','sources.csv','picks.csv']:
        copyfile(DEST/'holdout'/name,out/name)
    if not (work/'guard.hlsl').exists():
        (work/'guard.hlsl').write_text(shader('guard'),encoding='utf8')
    test(work)

if __name__=='__main__':replay(Path(sys.argv[1]))
