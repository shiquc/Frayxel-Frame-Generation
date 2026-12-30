"""Run the archived lab in build/route091 without modifying the SDK or the frozen results."""
import argparse
from pathlib import Path
import subprocess
import sys

# An embedded Python distribution can omit the script directory from sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        'Run prepare once. Try demo --device 1 to train and verify from image folders, or train --mode 87 --device 1. Use preview --practice '
        '--mode 87 [left.png right.png] or export --practice --mode 87. '
        'Use --profile NAME with train, preview --practice or export --practice to isolate outputs. Demo uses --profile demo. Omit --practice to load coefficients from the full experiment.'))
    parser.add_argument('action', help='prepare, demo, train, preview, export, unpack or a single TEST.md action')
    parser.add_argument('args', nargs=argparse.REMAINDER)
    cfg = parser.parse_args()
    # Verify the zip and its exact allowlist before loading any executable source.
    files = verify.files()
    lab = verify.WORK / 'experiments/route091'
    lab.mkdir(parents=True, exist_ok=True)
    for name in verify.SOURCE:
        if Path(name).suffix in ('.py', '.hlsl', '.html', '.md'):
            (lab / name).write_bytes(files[name])
    if cfg.action == 'unpack':
        print(lab)
        return
    action = {'prepare': 'build', 'train': 'practice', 'demo': 'video_examples'}.get(cfg.action, cfg.action)
    if action != 'build' and not (verify.WORK / 'out/Release/micro091.dll').is_file():
        parser.error('Run prepare first to build the isolated D3D11 probe')
    try:
        subprocess.run([sys.executable, '-B', '-X', 'utf8', lab / 'run.py', action, *cfg.args], check=True)
    except subprocess.CalledProcessError as e:
        raise SystemExit(e.returncode) from None


if __name__ == '__main__':
    main()
