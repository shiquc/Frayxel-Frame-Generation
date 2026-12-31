"""Fixed experiments. All definitions here use only the Python standard library."""
from pathlib import Path
from zipfile import ZipFile
import sys

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p/'experiments/student091/spec.py').is_file())
PARENT = ROOT/'experiments/student091'
sys.path.insert(0,str(PARENT))
import spec as s
from spec import sha,parse
from design import windows

PIN = '5d435361198632217e0f2760c447bb6879ac60fc9c8206a0da086bf2463618e2'
WORK = ROOT/'build/transfer091'
CACHE = ROOT.parent/'.test-tmp/frayxel-transfer091'
CLIPS = ROOT.parent/'.test-tmp/frayxel-game-library'
LIB = ROOT/'experiments/game_library/tested.csv'
SET = ('command-and-conquer','dune-2000','faster-rockets','red-alert',
       '10','11','12','13','15','16','18','20','4','5','6','8','9','network-selection')
STUDENTS = (30002,30006,31006,32007)
CANDIDATES = (31012,32013)
GRID = (41000,41001,41002)
COMBINED = {41112:(41001,31012),41113:(41001,32013),41212:(41002,31012),41213:(41002,32013)}
CONTROL = (0,1000,1149,20014,30002,30006,31010,32011,31012,32012,32013)
FULL = (*CONTROL,*GRID,*COMBINED)
REPLAY = (0,1000,31012,32013,*GRID,*COMBINED)
METHODS = {m:s.NAMES[m] for m in CONTROL}
METHODS.update({41000:'24–72 像素过渡',41001:'72–96 像素过渡',41002:'投影外沿过渡',
                41112:'72–96 加线性',41113:'72–96 加网络',
                41212:'投影外沿加线性',41213:'投影外沿加网络'})


def parent():
    s.check_parent()
    if sha((PARENT/'records.zip').read_bytes())!=PIN:
        raise ValueError('Unexpected student091 version')


def previous(name):
    with ZipFile(PARENT/'records.zip') as z:
        return parse(z.read('results/'+name+'.csv'))


def read(name):
    return parse((WORK/(name+'.csv')).read_bytes())


def clips():
    index = {r['id']:r for r in parse(LIB.read_bytes())}
    out = []
    used = {c for _,_,c,*_ in windows()}
    train = {g.casefold() for _,g,*_ in windows()}
    for key in SET:
        r = index[key]
        game = r['game'].split('/')[0]
        assert key not in used and game.casefold() not in train
        sel = dict(pair.split('=') for pair in r['local_guard4'].split())
        starts = [int(sel[role]) for role in ('median','peak')]
        assert abs(starts[1]-starts[0])>=7
        for role,start in zip(('median','peak'),starts):
            assert 0<=start and start+6<int(r['frames'])
            out.append((key,game,role,start,r['sha256']))
    assert len({r[1].casefold() for r in out})==15
    return out


def pairs():
    return [(n,(6-n)//2) for n in (2,4,6)]

SUITES = {'portable':FULL,'integrated':FULL,'fast':REPLAY,'middle':REPLAY,'reg':REPLAY}
TESTED = ('portable','integrated')
SUITE_NAMES = {'portable':'15 款 · T600','integrated':'15 款 · Radeon',
               'fast':'原 6 款 · 快转','middle':'原 9 款 · 中点','reg':'原 9 款 · 长窗口'}


def split(items):
    return {k:items[k] for k in items if k.startswith('limit_')}


def membership(name):
    if name in TESTED:
        return {(c,str(start),str(n)):(title,role) for c,title,role,start,_ in clips() for n,_ in pairs()}
    return {(c,str(start if span==6 else start+j),str(n)):(title,'')
            for _,title,c,start,span,_ in windows() for n,j in s.d.cases(name,span)}


def tags(name,c,b,n,info):
    title,role = info[c,b,n]
    yield 'all','all'
    yield 'game',title
    yield 'factor',n
    if name in TESTED:
        yield 'window',role

VIEW = (0,1000,1149,20014,31012,32013,41001,41112,41113,41212,41213)


def selection(rows):
    keys = {}
    for a in rows:
        if a['n']!='6':
            continue
        key = a['clip'],int(a['start']),int(a['k'])
        keys.setdefault(key,{})[int(a['mode'])] = int(a['sse'])
    if len(keys)!=180:
        raise ValueError('First run the full fixed-weight test on T600')
    for i,(m,b) in enumerate(((31012,1000),(32013,31012),(41112,31012))):
        seq = sorted((v[m]-v[b],*k) for k,v in keys.items())
        for j,(_,clip,start,k) in enumerate((seq[0],seq[-1])):
            yield 2*i+j,clip,start,k,m,b


# Direct and loop-based paired fusion use the same grid and the same weights.
CONFIRM = (0,1000,30006,31012,31013)
DIRECT = (30006,31012,32013)
ROLLED = {43006:30006,43112:31012,43113:32013}
IDS = (0,1000,*DIRECT,*ROLLED)
KEY = {m:(m if m in (0,1000) else 1050+i) for i,m in enumerate(IDS)}
FIELDS = 'api card device clip start fold mode key'
SIDE = ['lab','stock','stock','lab']
