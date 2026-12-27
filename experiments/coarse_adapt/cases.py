"""Replay preregistered games and controlled translations. No fresh windows."""
from experiments.coarse_adapt.run import *
from experiments.pan_luma.select import inputs,normal
from experiments.pan_luma.follow import fast
from experiments.pan_luma.probe import pan
from experiments.pan_luma.sweep import translated

def pan_windows():
    folder=HERE.parent/'pan_luma/results'
    selected={}
    for name in ['windows','adjacent']:
        for r in read(folder/(name+'.csv')):
            if fast(r) or r['group']=='control':
                selected[r['clip'],int(r['start'])]='fast' if fast(r) else 'quiet'
    assert list(selected.values()).count('fast')==74
    for path,row in inputs(TMP):
        c=row['id']
        starts={i for clip,i in selected if clip==c}
        if not starts:continue
        v=cv.VideoCapture(str(path))
        seq=[]
        needed={i+j for i in starts for j in range(5)}
        try:
            for pos in range(max(needed)+1):
                if pos not in needed:
                    assert v.grab()
                    continue
                ok,bgr=v.read()
                assert ok
                rgba=cv.cvtColor(normal(bgr,not row['scan4_start_last_stride']),cv.COLOR_RGB2RGBA)
                seq=seq[-4:]+[rgba]
                if pos-4 in starts:
                    yield c,pos-4,selected[c,pos-4],seq
        finally:v.release()

def stress():
    for dx in (0,8,12,16,18,19,20,21,22,23,24,25,26,27,28,30,32,34,36,40,48,56,64,72):
        for sign in (1,-1):
            for dy in (0,2):
                if dx or sign==1:yield str(dx*sign),dy,'pattern',pan(dx*sign,dy)
    # Known diagonal and vertical displacements on a single frame from each source.
    for c,i,group,k,s in clips():
        if k!=0:continue
        for dx,dy in [(52,24),(-64,32),(0,48),(96,-12),(-116,32)]:
            yield c,f'{dx}_{dy}','shift',translated(s[2],dx,dy)

def cases():
    yield from bench.cases('grid')
    yield from pan_windows()
    yield from stress()
