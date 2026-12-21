"""Fixed regression windows chosen from the earlier burst scan."""
import csv
import hashlib
from pathlib import Path
from collections import defaultdict
from itertools import islice
from tempfile import TemporaryDirectory
import sys
import cv2
import numpy as np
from experiments.bursts.scan import endpoints, rgba, variants, frames

HERE = Path(__file__).resolve().parent
DATA = HERE.parent/'bursts/results'


def select():
    groups = defaultdict(lambda: defaultdict(list))
    with (DATA/'metrics.csv').open() as f:
        for r in csv.DictReader(f):
            groups[r['clip']][int(r['start'])].append(r)
    for clip, batches in groups.items():
        scores = sorted((max(float(r['peak']) for r in rows), start)
                        for start, rows in batches.items()
                        if any(min(float(r['from_a']),float(r['from_b'])) > 0 for r in rows))
        for group, (_, start) in zip(['median','peak'], [scores[len(scores)//2], scores[-1]]):
            yield clip, group, start


def measure(seq, gpus, timing, key):
    a,b,out = endpoints(seq)
    if key[1] == 'median' and key[0] in ('5','6','network-selection','20'):
        for t in range(46):
            for name in list(gpus)[::(-1)**t]:
                ms = rgba(gpus[name],a,b,4,out)
                if t >= 6:
                    timing.writerow([*key,t-6,name,*ms])
    pred = []
    for gpu in gpus.values():
        rgba(gpu,a,b,4,out)
        pred.append(out[:,:,:,:3].copy())
    for i, (base, trial, ref) in enumerate(zip(*pred, seq[1:-1]),1):
        def err(x):
            return np.abs(x.astype(np.int16)-ref).sum(axis=2,dtype=np.int32)
        before, after = err(base), err(trial)
        count = max(1,before.size//100)
        worst = np.argpartition(before.ravel(),-count)[-count:]
        blend = err(cv2.addWeighted(seq[0],1-i/4,seq[-1],i/4,0))
        delta = after-before
        changed = np.any(base!=trial,axis=2)
        yield [*key,i,before.size,changed.sum(),(delta<0).sum(),(delta>0).sum(),
               before.sum(),after.sum(),count,changed.ravel()[worst].sum(),
               before.ravel()[worst].sum(),after.ravel()[worst].sum(),
               np.minimum(before,blend).ravel()[worst].sum(),
               (before>=180).sum(),(after>=180).sum()]


def run(clips, folder, dest, cache_dir):
    dest.mkdir(exist_ok=True,parents=True)
    with (DATA/'clips.csv').open() as f:
        hashes = {r['clip']:r['sha256'] for r in csv.DictReader(f)}
    picks = list(select())
    with (dest/'quality.csv').open('w',newline='') as f, (dest/'timing.csv').open('w',newline='') as t:
        q = csv.writer(f,lineterminator='\n')
        q.writerow('clip group start adapter slot pixels changed better worse base trial top hits top_base top_trial top_oracle severe_base severe_trial'.split())
        timing = csv.writer(t,lineterminator='\n')
        timing.writerow('clip group start adapter round method flow_ms fusion_ms'.split())
        for adapter in [1,0]:
            with variants(folder,adapter,['base','trial'],False) as gpus:
                for clip, group, start in picks:
                    path = clips/(clip+'.mp4')
                    if not path.exists():
                        path = clips/'extra'/path.name
                    if hashlib.sha256(path.read_bytes()).hexdigest()!=hashes[clip]:
                        raise ValueError(path)
                    cache = cache_dir/f'{clip}-{start}.npy'
                    if adapter == 1:
                        stream = frames(path)
                        seq = list(islice(stream,start,start+5))
                        stream.close()
                        np.save(cache,np.array(seq))
                    else:
                        seq = np.load(cache)
                    q.writerows(measure(seq,gpus,timing,[clip,group,start,adapter]))
                    f.flush()
            print(adapter,flush=True)


if __name__ == '__main__':
    cv2.setNumThreads(2)
    clips, folder, dest = map(Path, sys.argv[1:])
    with TemporaryDirectory(dir=folder) as directory:
        run(clips, folder, dest, Path(directory))
