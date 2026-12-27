from pathlib import Path
import csv,sys,hashlib,collections
D=Path(__file__).resolve().parent; T=D.parent
sys.path.insert(0,str(D))
from experiments.history.evaluate import SOURCES
from experiments.game_library.seen import lookup
def read(path):
    with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def records():
    registry=read(Path('experiments/game_library/tested.csv'))
    known={r['sha256']:r for r in registry}
    clips={};history=[]
    for name,path,starts in SOURCES:
        f=T/path
        if not f.exists():
            print('missing',name,f);continue
        r=known[hashlib.sha256(f.read_bytes()).hexdigest()]
        clips[r['id']]=(r,f)
        history.extend([('six',r['id'],s,6) for s in starts])
    core=[]
    for r in read(T/'frayxel-tiny-choice-075/manifest-1.csv'):
        if r['split']=='train':continue
        c,s,n=r['clip'],int(r['start']),int(r['n'])
        if c not in clips:
            f=T/'frayxel-game-library'/(c+'.mp4')
            if not f.exists():f=f.parent/'extra'/f.name
            row=known[hashlib.sha256(f.read_bytes()).hexdigest()]
            assert row['id']==c
            clips[c]=(row,f)
        core.append((r['split'],c,s,n))
    recorded={(r['case'],int(r['rate'])) for r in read(Path('experiments/confidence/results/scores-1.csv')) if r['region']=='all'}
    for name,path,starts in SOURCES:
        assert all((f'{name}/{s}',6) in recorded for s in starts)
    ret=[]
    for group,c,s,n in core+history:
        r,f=clips[c]
        ret.append(dict(group=group,clip=c,game=r['game'].lower().split('/')[0],start=s,n=n,path=str(f),sha=r['sha256'],ab=lookup(r,s,s+n),pa=lookup(r,s-n,s)))
    return ret
if __name__=='__main__':
    rows=records()
    print(len(rows),collections.Counter((r['group'],r['ab'],r['pa']) for r in rows))
    print({r['clip']:r['game'] for r in rows})
    assert len(rows)==111
    with (D/'source.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
