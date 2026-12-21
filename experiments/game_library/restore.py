"""Restore evaluation-only clips outside the repository and check SHA-256."""
import argparse
import csv
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def restore(folder):
    folder = folder.resolve()
    if HERE.parents[1] in (folder, *folder.parents):
        raise ValueError("Store evaluation footage outside the checkout")
    folder.mkdir(parents=True, exist_ok=True)
    with (HERE/'inventory.csv').open() as f:
        hashes = {r['id']: r['sha256'] for r in csv.DictReader(f)}
    with (HERE/'sources.csv').open() as f:
        sources = list(csv.DictReader(f))
    with TemporaryDirectory(dir=folder) as temp:
        for r in sources:
            path = folder / (r['id']+'.mp4')
            file = path if path.exists() else Path(temp)/path.name
            if not file.exists():
                subprocess.run(['curl.exe', '-fsSL', '--max-time', '300', '--retry', '2',
                                '-o', str(file), r['url']], check=True)
            if sha256(file.read_bytes()).hexdigest() != hashes[r['id']]:
                raise ValueError(f'Unexpected content for {path.name}')
            if file != path:
                file.rename(path)
            print(path.name, r['game'], 'OK')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    restore(p.parse_args().folder)
