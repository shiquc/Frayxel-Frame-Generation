"""Rebuild the local game-held-out study using the pinned isolated D3D11 probe."""
import argparse
import subprocess
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify
from design import ROOT, WORK, SHAPES, GROUPS


def main():
    p = argparse.ArgumentParser(description=__doc__,epilog='Use trial --help to train on your own images or run a self-contained example.')
    p.add_argument('action',choices=['unpack','prepare','synthetic','sample','fit','balance','checks',
                                    *GROUPS,'timing','gallery','motion','limit_long','local','failures','synthetic_test','trial','cases','limit_motion','limit_checks','limit_time',
                                    'native_build','native_smoke','native_video','native_time'])
    p.add_argument('--cache',type=Path,help='Read DXC and Vulkan paths from this CMakeCache.txt for native_build')
    p.add_argument('--fold',type=int,nargs='+',choices=range(1,10))
    is_trial = sys.argv[1:2]==['trial']
    cfg = p.parse_args(['trial'] if is_trial else None)
    if cfg.fold and cfg.action not in ('fit','balance'):
        p.error('--fold only applies to fit or balance')
    if cfg.cache and cfg.action!='native_build':
        p.error('--cache only applies to native_build')
    verify.require_prior()
    data = verify.unpacked()
    work = WORK/'lab'
    work.mkdir(exist_ok=True,parents=True)
    for name in verify.SOURCE:
        path = work/name
        if not path.is_file() or path.read_bytes()!=data[name]:
            path.write_bytes(data[name])
    if cfg.action=='unpack':
        print(work)
        return
    command = [sys.executable,'-B','-X','utf8','-u']
    prior = [*command,ROOT/'experiments/visibility091/use.py']
    if cfg.action=='prepare':
        cmd = [*prior,'prepare']
    elif cfg.action=='synthetic':
        cmd = [*prior,'train','--mode',*map(str,SHAPES),'--device','1','--profile','heldSynth']
    else:
        if not (ROOT/'build/visibility091/out/Release/micro091.dll').is_file() and not (is_trial and '--help' in sys.argv):
            p.error('Run prepare first')
        subprocess.run([*prior,'unpack'],check=True)
        if is_trial:
            cmd = [*command,work/'trial.py',*sys.argv[2:]]
        elif cfg.action.startswith('native_'):
            cmd = [*command,work/'portable.py',cfg.action]
            if cfg.cache:
                cmd.extend(['--cache',str(cfg.cache.resolve())])
        elif cfg.action=='cases':
            cmd = [*command,work/'casebook.py']
        elif cfg.action=='balance':
            cmd = [*command,work/'balance.py']
        elif cfg.action in ('local','failures','synthetic_test'):
            cmd = [*command,work/'limits.py',cfg.action.removesuffix('_test')]
        else:
            cmd = [*command,work/'study.py',cfg.action]
        if cfg.fold:
            cmd.extend(['--fold',*map(str,cfg.fold)])
    raise SystemExit(subprocess.call(cmd,cwd=ROOT))


if __name__=='__main__':
    main()
