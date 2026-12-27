"""Fixed continuous samples on additional recordings, with shared endpoint frames."""
import csv, hashlib
from experiments.texture_pack.probe import *
from experiments.pan_luma.select import inputs,normal,LEDGER
from experiments.game_library.seen import lookup
from experiments.turn_scenes.scan import CLIPS
from experiments.coarse_adapt.holdout import FILES

HERE=Path(__file__).resolve().parent
def clips():
    for path,row in inputs(TMP):
        yield path,row,('hd' if not row['scan4_start_last_stride'] else 'small')
    with LEDGER.open(encoding='utf8') as f:
        for row in csv.DictReader(f):
            tag,_,name=row['id'].partition('-')
            if tag=='minecraft':path=TMP/'frayxel-minecraft-081'/(row['game'].split('/')[-1]+'.mp4')
            elif tag in ('turn','adapt'):path={**CLIPS,**FILES}[name]
            else:continue
            assert hashlib.sha256(path.read_bytes()).hexdigest()==row['sha256']
            yield path,row,'native'

def windows(row,fracs):
    count=int(row['frames'])
    for frac in fracs:
        center=int(count*frac)-16
        possible=sorted(range(max(0,center-count//10),min(count-32,center+count//10)),key=lambda i:abs(i-center))
        yield next((i for i in possible if lookup(row,i,i+32).startswith('KNOWN')),possible[0])

def read(path,mode,starts):
    cap=cv.VideoCapture(str(path))
    k=0
    for start in starts:
        assert start>=k
        while k<start:
            assert cap.grab(), (path,k)
            k+=1
        seq=[]
        for _ in range(33):
            ok,bgr=cap.read()
            assert ok,(path,k)
            k+=1
            seq.append(cv.cvtColor(bgr,cv.COLOR_BGR2RGBA) if mode=='native' else
                       cv.cvtColor(normal(bgr,mode=='hd'),cv.COLOR_RGB2RGBA))
        yield start,seq
    cap.release()

def run(work,src,dev):
    folder=work/'examples'
    folder.mkdir(exist_ok=True)
    best={}
    with (work/'frames.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'clip window start n slot card method sse l1 edge temporal bad moving')
        for c,(path,mode,starts) in src.items():
            print('clip',c,starts,flush=True)
            for start,seq in read(path,mode,starts):
                bands=[edge(r) for r in seq]
                for n in (2,4):
                    for i in range(0,32,n):
                        s=seq[i:i+n+1]
                        masks=bands[i+1:i+n]
                        motion=cv.compare(peak(s[0],s[-1]),24,cv.CMP_GT)
                        moving=[cv.bitwise_and(motion,m) for m in masks]
                        for card,gpus in dev.items():
                            for m,g in gpus.items():
                                u=pair(g,s[0],s[-1],n)
                                if m!='base' and np.array_equal(base,u):rows=ref
                                else:
                                    rows=list(metrics(s,u,masks))
                                    for j,r in enumerate(rows):
                                        r.append(round(cv.norm(s[j+1],u[j],cv.NORM_L1,moving[j])))
                                if m=='base':base,ref=u,rows
                                elif card==1 and rows is not ref:
                                    consider(folder,best,c,start+i,n,m,s,base,u,rows,ref)
                                for j,r in enumerate(rows,1):log.writerow([c,start,start+i,n,j,card,m,*r])

def frozen(work,stage,ids=None):
    plan=HERE/'results/plan.csv'
    if not plan.exists():return None
    with plan.open(encoding='utf8') as f:
        rows=[r for r in csv.DictReader(f) if r['stage']==stage]
    expected={r['clip'] for r in rows}
    if ids is not None:assert set(ids)==expected
    src={}
    for path,row,mode in clips():
        c=row['id']
        if c in expected:
            chosen=[r for r in rows if r['clip']==c]
            assert all(r['mode']==mode and r['game']==row['game'] for r in chosen)
            src[c]=(path,mode,sorted(int(r['window']) for r in chosen))
    assert set(src)==expected
    work.mkdir(exist_ok=True)
    with (work/'windows.csv').open('x',newline='',encoding='utf8') as f:
        cols='clip game mode window history'
        log=table(f,cols)
        for r in rows:log.writerow([r[k] for k in cols.split()])
    return src

def freeze(work,frac,ids=None):
    saved=frozen(work,'repeat' if ids else 'main',ids)
    if saved:return saved
    work.mkdir(exist_ok=True)
    src={}
    with (work/'windows.csv').open('x',newline='',encoding='utf8') as f:
        log=table(f,'clip game mode window history')
        for path,row,mode in clips():
            c=row['id']
            if ids and c not in ids:continue
            starts=list(windows(row,frac))
            src[c]=(path,mode,starts)
            for i in starts:log.writerow([c,row['game'],mode,i,lookup(row,i,i+32)])
    return src

if __name__=='__main__':
    work=Path(sys.argv[1])
    src=freeze(work,[.25,.75])
    assert len(src)==43
    with ExitStack() as stack:
        dev={c:stack.enter_context(devices(TMP/'frayxel-pack084',c,['base','half4'])) for c in (1,0)}
        run(work,src,dev)
