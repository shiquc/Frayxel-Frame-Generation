#!/usr/bin/env python3
"""Export the exact trained weights into the standalone Metal runtime."""
import argparse
import json
import math
from pathlib import Path


def fmt(v):
    if not math.isfinite(v):
        raise ValueError('Invalid weights')
    number=format(v,'.9g')
    if '.' not in number and 'e' not in number:
        number+='.0'
    return number+'f'


def export(model, template, output, gain=1., protect=0, gate=0, lines=0):
    info=json.loads(model.read_text())
    version=info['version']
    if (version,len(info['features'])) not in ((1,24),(2,27)):
        raise ValueError('Wrong feature version')
    layers=info['layer']
    h=len(layers[0]['b'])
    d=(len(info['features']),h,h,3+version)
    parts=[f'#define CINEMA_VERSION {version}',f'#define CINEMA_INPUT {d[0]}',f'#define CINEMA_HIDDEN {h}']
    for j,l in enumerate(layers):
        if any(len(r)!=d[j] for r in l['w']) or len(l['w'])!=d[j+1] or len(l['b'])!=d[j+1]:
            raise ValueError(f'Layer {j} dimensions')
        v=','.join(','.join(fmt(x) for x in r) for r in l['w'])
        parts.append(f'constant float w{j}[{d[j]*d[j+1]}] = {{{v}}};')
        v=','.join(fmt(x) for x in l['b'])
        parts.append(f'constant float b{j}[{d[j+1]}] = {{{v}}};')
    part='\n'.join(parts)
    text=f'#define CINEMA_MODEL_GAIN {fmt(gain)}\n#define CINEMA_PROTECT {protect}\n#define CINEMA_GATE {gate}\n'
    if lines: text+=f'#define CINEMA_LINE {lines}\n'
    text+=template.read_text().replace('/* CINEMA_WEIGHTS */',part)
    output.write_text(text)


if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('model',type=Path)
    a.add_argument('template',type=Path)
    a.add_argument('output',type=Path)
    a.add_argument('--gain',type=float,default=1.)
    a.add_argument('--protect',type=int,default=0)
    a.add_argument('--gate',type=int,default=0)
    v=a.parse_args()
    export(v.model,v.template,v.output,v.gain,v.protect,v.gate)
