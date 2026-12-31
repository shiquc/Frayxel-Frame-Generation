"""Capture byte-for-byte RGB outputs on analytic test cases for the local comparison viewer."""
import base64
import json
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bench import Probe, out, scene


def capture():
    inputs=[
        ('密集栏杆与遮挡 · 明显改善','depth',10,-17.25,0),
        ('倾斜线条 · 普通校正退化','tilted',7,-8.25,1),
        ('低速运动 · 完整方案退化','depth',13,3.25,1),
        ('高速移动 · 超出校正范围','flat',19,22.25,0),
    ]
    results=[]
    with Probe(1) as p:
        for label,kind,pitch,speed,axis in inputs:
            seed=int(777000+pitch*1000+speed*20+axis)
            seq,mask=scene(kind,pitch,speed,axis,seed)
            frames=[seq[1]]
            for m in (0,2,7,8):
                p.mode(seq[0].shape,m)
                frames.append(p.interpolate_batch(seq[0],seq[-1],2)[0])
            scores=[round(float(np.abs(a[mask].astype('i2')-seq[1][mask]).mean()),3) for a in frames]
            results.append(dict(label=label,pitch=pitch,speed=speed,scores=scores,
                           rgb=[base64.b64encode(a.tobytes()).decode('ascii') for a in frames]))
    tpl=Path(__file__).with_name('viewer.html').read_text(encoding='utf8')
    (out/'compare.html').write_text(tpl.replace('/*DATA*/[]',json.dumps(results,ensure_ascii=False)),encoding='utf8')


if __name__=='__main__':
    capture()
