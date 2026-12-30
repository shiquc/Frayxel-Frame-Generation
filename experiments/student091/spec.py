"""Public experiment definitions and file layout, Python standard library only."""
from pathlib import Path
import sys
import csv
import io
import hashlib
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p/'experiments/holdout091/design.py').exists())
PARENT = ROOT/'experiments/holdout091'
WORK = ROOT/'build/student091'
CACHE = ROOT.parent/'.test-tmp/frayxel-student091'
PREV = PARENT/'records.zip'
PIN = '8ae2bcb414614059176dc3c7d798f6acaeb6ab38ed093891d8770d8dff8915f7'
sys.path.insert(0,str(PARENT))
import design as d

SEED = 7321
BASE = (0,1000,1149,1600,20002,20003,20014,20016)
# Feature family (C = original center, R = conservative register-only),
# student target (direct vs 3/4 soft target), hidden width.
VARIANTS = {30000+4*i+2*j+k:(name,soft,h) for i,name in enumerate(('C','R'))
            for j,soft in enumerate((False,True)) for k,h in enumerate((0,4))}
ALIASES = {30008:30007,30009:30007,30010:30006,30011:30007}
MODES = (*BASE,*VARIANTS,*ALIASES)
FIXED = {30008:1000,30009:1600}
FLAT = {30010,30011}
SETS = ('fast','middle','reg','radeon')
NAMES = {0:'原版',1000:'固定网格',1149:'网格与两处固定',1600:'只学外沿',
         **{m:d.LABELS[m] for m in BASE if m>=20000},
         30008:'仅网格 + R 蒸馏网络',30009:'学习外沿 + R 蒸馏网络',
         30010:'R 蒸馏线性 · 无分支',30011:'R 蒸馏网络 · 无分支'}
for m,(name,soft,h) in VARIANTS.items():
    NAMES[m] = name+(' 蒸馏' if soft else ' 直接')+('网络' if h else '线性')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def parse(raw):
    return list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))


def earlier(name):
    with ZipFile(PREV) as z:
        return parse(z.read('results/'+name+'.csv'))


def read(name):
    return parse((WORK/(name+'.csv')).read_bytes())


def check_parent():
    if sha(PREV.read_bytes())!=PIN:
        raise ValueError('Unexpected holdout091 version')

# Same R gate, now capture at the actual point of intervention, after 1149.
MORE = {31000+4*i+2*j+k:(family,soft,h) for i,family in enumerate(('R','X'))
        for j,soft in enumerate((False,True)) for k,h in enumerate((0,4))}
CAP = {31008:31004,31009:31005,31010:31006,31011:31007,31012:31006,31013:31007}
EXTRA = (0,1000,1149,20014,30006,30007,*MORE,*CAP)
for m,(kind,soft,h) in MORE.items():
    NAMES[m] = kind+' 校正后'+('蒸馏' if soft else '直接')+('网络' if h else '线性')
for m,b in CAP.items():
    NAMES[m] = NAMES[b].replace('校正后','')+(' · 仅网格限幅' if m>=31012 else ' · 分歧限幅')
SERIES = {'main':MODES,'extra':EXTRA}

NATIVE = (0,1000,1149,20014,30006,31008,31010,31011,31012,31013)


def native_key(fold,m):
    return m if m<20000 else 1000+fold*100+NATIVE.index(m)

REPEAT = {32005:MORE[31005],32007:MORE[31007]}
STRICT = {32008,32010,32012,32014}
CAP.update({32009:32005,32011:32007,32013:32007,32008:31004,32010:31006,32012:31006,32014:32007})
GRID_ONLY = {30008,31012,31013,32012,32013}
SERIES['repeat'] = (0,1000,1149,31008,31010,31012,31005,31007,31009,31011,31013,
                    32005,32007,32009,32011,32013,32008,32010,32012,32014)
FAMILIES = {'main':VARIANTS,'extra':MORE,'repeat':REPEAT}
for m in (31005,31007,31009,31011,31013):
    NAMES[m+1000] = NAMES[m]+' 6400'
    NAMES[m] += ' 3600'
NAMES.update({32008:'X 直接线性 · 双条件',32010:'X 蒸馏线性 · 双条件',
              32012:'X 蒸馏线性 · 仅网格双条件',32014:'X 蒸馏网络 · 双条件 6400'})


def steps_for(m):
    # Retain the original shorter twelve-feature fits for paired reproduction.
    return 3600 if m in (31005,31007) or not (VARIANTS|MORE|REPEAT)[m][2] else 6400


def parity_ids(tag):
    lower,upper = {'main':(30000,30008),'extra':(31000,31014),'repeat':(32000,32015)}[tag]
    return tuple(m for m in SERIES[tag] if lower<=m<upper)

GALLERY = (0,1000,1149,1600,20002,20003,20014,20016,30001,30002,30005,30006,30007,
           31004,31006,31008,31010,31011,31012,31013,32007,32010,32011,32012,32013,32014)


def selected(photometry):
    for name,f,c,b,j,n,k in d.native_sets():
        if name!='six':
            yield int(name),f,c,b,j,n,k
    # Both strongest directions of an error change. Restrict additional examples
    # to the 6x wide-interval cases that have real intermediate images.
    scores = {}
    for x in photometry:
        m = int(x['mode'])
        if x['n']=='6' and m in (1149,31010):
            key = x['clip'],int(x['start']),int(x['k'])
            scores.setdefault(key,{})[m] = int(x['sse'])
    if len(scores)!=150:
        raise ValueError('Complete the fast extra group before review')
    order = sorted((v[31010]-v[1149],*k) for k,v in scores.items())
    owner = {c:f for f,_,c,*_ in d.windows()}
    for i,(_,c,b,k) in enumerate((order[0],order[-1]),3):
        yield i,owner[c],c,b,0,6,k
