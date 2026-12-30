"""Shared definitions for game-level cross-validation. Standard library only."""
from pathlib import Path
import csv
import hashlib
import io
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p/'experiments/visibility091/verify.py').is_file())
WORK = ROOT/'build/holdout091'
CACHE = ROOT.parent/'.test-tmp/frayxel-holdout091'
PREVIOUS = ROOT/'experiments/visibility091/records.zip'
SEED = 7321
BRANCHES = ((100, 101, 151), (120, 121, 167), (520, 514))
HEADS = sum(BRANCHES, ())
SHAPES = (1140, 1177, 1600, 1602, 1526, 1527, 1610)
CONTROLS = (0, 1000, 1149, *SHAPES)
ALL = (*CONTROLS, *(p+m for p in (2000, 4000) for m in SHAPES), 7527, 9527)
SMALL = (0, 1000, 1149, 1177, 1527, 1600, 1610, 3140, 3177, 3526, 3527, 3600,
         3602, 3610, 5177, 5527, 5600, 5610, 7527, 9527)
TIMED = (0, 1000, 1149, *SHAPES, 3140, 3177, 3526, 3527, 3600, 3602, 3610, 5177, 5527)
GROUPS = {'fast': ALL, 'middle': ALL, 'reg': SMALL, 'radeon': SMALL}
PARTS = {1140:(101,121), 1177:(151,167), 1600:(151,), 1602:(100,120),
         1526:(151,167,520), 1527:(151,167,514), 1610:(151,167,514)}


def shape(m):
    return m if m < 2000 or m>=20000 else m % 1000 + 1000


def source(m, head):
    if m >= 10000:
        return m//1000 if head in (514,520) else 0
    if m in (7526,7527):
        return 2 if head in (514,520) else 0
    if m == 9527:
        return 0 if head == 514 else 2
    if m < 2000:
        return 0
    return 2 if m < 4000 else 6


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def table(blob):
    return list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'))))


def earlier(name):
    with ZipFile(PREVIOUS) as z:
        return table(z.read('results/'+name+'.csv'))


def read(name):
    return table((WORK/(name+'.csv')).read_bytes())


def windows():
    games = {v['id']:v['game'] for v in table((ROOT/'experiments/game_library/tested.csv').read_bytes())}
    rows = earlier('windows')
    names = sorted({games[x['clip']] for x in rows})
    for x in rows:
        title = games[x['clip']]
        yield names.index(title)+1, title, x['clip'], int(x['start']), int(x['span']), x['decoded_sha256']


def intervals(span, n):
    if n == 6 or span == 6:
        return ((span-n)//2,)
    return tuple(range(0, span, n))


def cases(group, span):
    if group in ('fast','radeon','ratio_fast','limit_fast','limit_amd') and span == 6:
        return tuple((n,(span-n)//2) for n in (2,4,6))
    if group in ('middle','ratio_mid','limit_mid') and span == 12:
        return tuple((2,j) for j in range(0,12,2))
    if group in ('reg','limit_reg') and span == 12:
        return tuple((n,span-n) for n in (2,4,6))
    return ()


def foldset():
    return sorted({r[0] for r in windows()})


def signature(items):
    return sha(('\n'.join(items)+'\n').encode())


def training(items, fold, gap, kind):
    use = [r for r in items if int(r['fold']) != fold and int(r['gap']) == gap]
    return use, signature([str(r['item'])+' '+r[kind+'_sha'] for r in use])


SELECTION = (
    (1177,3177,'基础两支 · 实录 2×','原程序化训练'),
    (1527,3527,'完整彩字 · 实录 2×','原程序化训练'),
    (3527,5527,'完整彩字 · 实录 6×','实录 2× 训练'),
    (3526,3527,'彩字网络 · 实录 2×','同损失线性彩字'),
    (1149,3600,'学习外沿 · 实录 2×','两个固定权重'),
    (1527,7527,'仅彩字用实录 2×','原程序化训练'),
    (1527,9527,'仅基础用实录 2×','原程序化训练'),
)


MOTION = (0,1000,1149,1177,1526,1527,1600,1610,3140,3177,3526,3527,3600,3610,
          5177,5527,5600,7527,9527)


SCHEMES = ('pixel','even','sqrt','blend')
INITIAL = (SEED,18421,36791)
BALANCED = (0,1177,1526,1527,7526,7527,10526,10527,12526,12527,14526,14527)


EXTRA = {10:'even',12:'sqrt',14:'blend'}
GROUPS.update(ratio_fast=BALANCED,ratio_mid=BALANCED)


# Hand-written guard alternatives are separate from the original cross-validation.
LIMITS = (0,1000,1149,1177,1526,1527,7526,7527,*range(20000,20019))
ERROR_CASES = (('fast','adapt-g316860',182,2,1),('middle','turn-c209793',887,2,1),
               ('reg','adapt-c169637',187,4,3))


GROUPS.update(limit_fast=LIMITS,limit_mid=LIMITS,limit_reg=LIMITS)
LABELS = {
    20000:'固定 + 程序化线性',20001:'固定 + 程序化网络',
    20002:'固定 + 实录线性',20003:'固定 + 实录网络',
    20004:'固定 + 混合线性',20005:'固定 + 混合网络',
    20006:'16 级限幅 · 线性',20007:'16 级限幅 · 网络',
    20008:'32 级限幅 · 线性',20009:'32 级限幅 · 网络',
    20010:'色差衰减 · 线性',20011:'色差衰减 · 网络',
    20012:'程序化上限 · 线性',20013:'程序化上限 · 网络',
    20014:'线性系数平均',20015:'线性分数取小',20016:'线性分数平均',
    20017:'手写中心规则',20018:'手写邻域规则',
}


CASE_MODES = (0,1000,1149,1177,1527,3177,3526,3527,5527,20002,20003,20007,20012,20013,20014,20016)
CASE_PEERS = (3527,3177,5527)


FOLLOW = (0,1000,1149,1177,1526,1527,20000,20001,20002,20003,20005,20007,
          20012,20013,20014,20016)
GROUPS['limit_amd'] = FOLLOW


NATIVE = (0,1149,20002,20003,20013,20014)


def roster():
    return list(dict.fromkeys((x['clip'],int(x['start'])) for x in earlier('matched')))


def native_key(fold, mode):
    # In the pinned host key%1000 selects a compositor. Each fold needs distinct coefficients.
    return mode if mode<20000 else 1000+fold*100+(mode-20000)


def native_sets():
    records = list(windows())
    for clip,start in roster():
        fold = next(f for f,_,c,s,n,_ in records if (c,s,n)==(clip,start,6))
        yield 'six',fold,clip,start,0,6,0
    for i,(suite,clip,start,n,k) in enumerate(ERROR_CASES):
        if suite=='fast':
            j = (6-n)//2
        else:
            origin = next(s for _,_,c,s,span,_ in records if span==12 and c==clip and s<=start<=s+span-n)
            j = start-origin
            start = origin
        fold = next(f for f,_,c,s,*_ in records if (c,s)==(clip,start))
        yield str(i),fold,clip,start,j,n,k
