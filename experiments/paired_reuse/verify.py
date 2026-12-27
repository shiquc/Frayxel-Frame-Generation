from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from report import *
for version in ('reuse','guard'):
    q=load(version+'_bytecode.csv')
    assert len(q)==166
    assert set(x['shader'] for x in q if x['equal']=='0')=={'standard8','paired.dxil','paired.spv'}
    quality(version);timing(version);apis(version)
a,b=load('frames.csv'),load('guard_frames.csv')
assert len(a)==len(b)==2628
for x,y in zip(a,b):
    assert all(x[z]==y[z] for z in 'group clip game start n card slot pixels'.split())
assert total(b,'changed')==0
assert total(load('guard_v2.csv'),'changed')==0
for v in load('guard_scenes.csv'):assert int(v['match'])==1
for name in ('ctest','guard_ctest'):
    assert '100% tests passed' in (D/(name+'.log')).read_text(encoding='utf8')
print('verified')
