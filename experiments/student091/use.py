"""Run a student demonstration or a stage of the isolated experiment."""
import argparse
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from spec import WORK,ROOT,PARENT,SETS
import audit


def main():
    cmd = [sys.executable,'-B','-X','utf8','-u']
    parser = argparse.ArgumentParser(description=__doc__,epilog=(
        'Use prepare, then trial --profile example --demo --gap 2. Use trial --help for your own footage. '
        'Run the original, --extra and --repeat groups separately.'))
    actions = ['unpack','prepare','trial','signals','fit','refit','repeat','long','motion','parity',
               'timing','checks','failures','synthetic','ports','gallery','flat','code',*SETS]
    parser.add_argument('action',choices=actions)
    parser.add_argument('args',nargs=argparse.REMAINDER)
    cfg = parser.parse_args()
    task = cfg.action
    contents = audit.unpacked()
    lab = WORK/'lab'
    lab.mkdir(exist_ok=True,parents=True)
    for name in audit.SOURCE:
        dest = lab/name
        if not dest.is_file() or dest.read_bytes()!=contents[name]:
            dest.write_bytes(contents[name])
    if task=='unpack':
        print(lab)
        return
    if task=='prepare':
        subprocess.run([*cmd,PARENT/'use.py','prepare'],check=True,cwd=ROOT)
        return
    if not (ROOT/'build/visibility091/out/Release/micro091.dll').exists():
        parser.error('Build the independent probe with prepare first.')
    subprocess.run([*cmd,PARENT/'use.py','unpack'],check=True,cwd=ROOT)
    subprocess.run([*cmd,ROOT/'experiments/visibility091/use.py','unpack'],check=True,cwd=ROOT)
    if task=='trial':
        args = [lab/'tryout.py']
    elif task=='signals':
        args = [lab/'signals.py']
    elif task in ('fit','refit','repeat'):
        args = [lab/'student.py',task]
    elif task in ('gallery','flat','code'):
        args = [lab/'reviewer.py',task]
    elif task=='ports':
        args = [lab/'ports.py']
    else:
        args = [lab/'render.py',task]
    raise SystemExit(subprocess.call([*cmd,*args,*cfg.args],cwd=ROOT))


if __name__=='__main__':
    try:
        main()
    except subprocess.CalledProcessError as e:
        raise SystemExit(e.returncode) from None
