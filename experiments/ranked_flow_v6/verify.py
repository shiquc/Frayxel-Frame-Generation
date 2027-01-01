"""Portable check of weights, recorded synthetic metrics and source bindings."""
from pathlib import Path
import csv
import hashlib
import json
import math
import statistics
import subprocess
import sys
import tempfile

root=Path(__file__).resolve().parent
weights=json.loads((root/'model/weights.json').read_text())
p=weights['params']
W,B,O=p['0.weight'],p['0.bias'],p['2.weight'][0]
assert weights['step']==2800 and len(W)==len(B)==len(O)==24
assert all(len(w)==20 for w in W)
assert sum(len(w) for w in W)+len(B)+len(O)+len(p['2.bias'])==529
def score(v):
    # Output bias omitted exactly as in the actual shader; it cancels in argmax.
    return sum(out*max(0,b+sum(x*y for x,y in zip(w,v))) for w,b,out in zip(W,B,O))
fixture=json.loads((root/'model/scorer-fixture.json').read_text())['cases']
assert len(fixture)>=16
for case in fixture:
    s=[score(v) for v in case['features']]
    assert all(math.isclose(a,b,rel_tol=2e-5,abs_tol=2e-5) for a,b in zip(s,case['scores']))
    assert max(range(9),key=s.__getitem__)==case['winner']
for prefix in ('metal','training/metal'):
    base=root/prefix
    manifest=json.loads((base/'bindings.json').read_text())
    assert {p.stem for p in base.glob('*.metal')}==set(manifest)
    for name,value in manifest.items():
        assert hashlib.sha256((base/(name+'.metal')).read_bytes()).hexdigest()==value['sha256']
with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)/'rank81.metal'
    expected=(root/'metal/rank81.metal').read_bytes()
    out.write_bytes(expected)
    subprocess.run([sys.executable,str(root/'training/export.py'),str(root/'model/weights.json'),str(out)],check=True)
    assert out.read_bytes()==expected
    # HLSL reference is an arithmetic-only spelling of the same scorer.
    body=expected.decode().split('// BEGIN WEIGHTS')[1].split('// END WEIGHTS')[0]
    assert body.replace('rank81(Features f)','FXFGRank81(FXFGFeatures81 f)') in (root/'model/rank81_reference.hlsli').read_text()
rows=[list(csv.DictReader((root/f'results/blind-build{v}.csv').open())) for v in (80,81)]
assert len(rows[0])==len(rows[1])==480
assert [r['name'] for r in rows[0]]==[r['name'] for r in rows[1]]
assert [r['cut'] for r in rows[0]]==[r['cut'] for r in rows[1]]
assert sum(int(r['cut']) for r in rows[0])==19
for v,data,expect in zip((80,81),rows,((32.205,43.451,76.379,51.847),(24.349,36.955,76.220,39.730))):
    stats=[sum(float(r[k]) for r in data)/sum(int(r[k+'N']) for r in data) for k in ('epe','bound','hidden','large')]
    assert all(abs(a-b)<.001 for a,b in zip(stats,expect))
    print('Build',v,'visible/boundary/hidden/large EPE:',*[round(x,3) for x in stats])
print(f'PASS: {len(fixture)} reference scorer groups, exact shader export, 18 production shader hashes, 480 paired blind records.')
