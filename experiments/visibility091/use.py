"""Run the archived SDR lab in build/visibility091. The SDK does not load its weights."""
import argparse
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify


def main():
    parser=argparse.ArgumentParser(description=__doc__,epilog=(
        'Use prepare once. Try demo --device 1 or train --mode 1177 --scenes 64 --device 1. '
        'Use preview --practice --mode 1177 [left.png right.png] or export --practice --mode 1177. '
        'The default practice directory is separate from the experiment. '
        'Use --profile NAME to isolate multiple datasets. See README.md for the input layout.'))
    parser.add_argument('action',help='prepare, train, demo, preview, score, export, unpack or one TEST.md action')
    parser.add_argument('args',nargs=argparse.REMAINDER)
    cfg=parser.parse_args()
    members=verify.files()
    lab=verify.WORK/'experiments/visibility091'
    lab.mkdir(parents=True,exist_ok=True)
    for name in verify.SOURCE:
        dest=lab/name
        if not dest.is_file() or dest.read_bytes()!=members[name]:
            dest.write_bytes(members[name])
    if cfg.action=='unpack':
        print(lab)
        return
    if cfg.action!='prepare' and not (verify.WORK/'out/Release/micro091.dll').is_file():
        parser.error('Run prepare first to build the isolated D3D11 probe')
    try:
        subprocess.run([sys.executable,'-B','-X','utf8','-u',lab/'run.py',cfg.action,*cfg.args],check=True)
    except subprocess.CalledProcessError as e:
        raise SystemExit(e.returncode) from None


if __name__=='__main__':
    main()
