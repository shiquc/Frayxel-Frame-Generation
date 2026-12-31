"""Expand checked transfer091 sources and run a single local stage."""
import argparse
import sys
import subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check
from protocol import WORK,ROOT,PARENT


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('task',choices=['unpack','prepare','fit','export','decode','portable','integrated','checks','fast',
                                  'long','motion','timing','gallery','preview','bridge'])
    p.add_argument('args',nargs=argparse.REMAINDER)
    a = p.parse_args()
    content = check.unpacked()
    lab = WORK/'lab'
    lab.mkdir(exist_ok=True,parents=True)
    for name in check.SOURCE:
        f = lab/name
        if not f.is_file() or f.read_bytes()!=content[name]:
            f.write_bytes(content[name])
    cmd = [sys.executable,'-B','-X','utf8','-u']
    if a.task=='unpack':
        print(lab)
        return
    if a.task=='prepare':
        raise SystemExit(subprocess.call([*cmd,PARENT/'use.py','prepare'],cwd=ROOT))
    if not (ROOT/'build/visibility091/out/Release/micro091.dll').exists():
        p.error('Use prepare to build the independent D3D11 probe first.')
    for where in (PARENT,ROOT/'experiments/holdout091',ROOT/'experiments/visibility091'):
        subprocess.run([*cmd,where/'use.py','unpack'],cwd=ROOT,check=True)
    if a.task in ('gallery','preview','bridge'):
        script = [lab/(a.task+'.py')]
    else:
        script = [lab/('freeze.py' if a.task in ('fit','export') else 'measure.py'),a.task]
    raise SystemExit(subprocess.call([*cmd,*script,*a.args],cwd=ROOT))


if __name__=='__main__':
    main()
