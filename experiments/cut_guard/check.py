"""Compare 075 and the isolated veto. Outputs stay outside the SDK."""
import csv
from itertools import islice, combinations
from pathlib import Path
import sys
import cv2
import numpy as np
from experiments.bursts.scan import frames, endpoints, rgba, variants, mae
from experiments.history.evaluate import SOURCES


def cases(root):
    for clip, start, n in [(5, 216, 6), (5, 220, 4), (5, 224, 6), (6, 60, 4)]:
        stream = frames(root / f'frayxel-game-library/{clip}.mp4')
        seq = list(islice(stream, start, start+n+1))
        stream.close()
        yield 'continuous', f'{clip}/{start}', seq
    stills = {}
    for tag, path, _ in SOURCES:
        stream = frames(root / path)
        im = next(islice(stream, 536, None))
        stream.close()
        stills[tag] = cv2.resize(im, (960, 540), interpolation=cv2.INTER_AREA)
    for (i, a), (j, b) in combinations(stills.items(), 2):
        yield 'splice', i+'-'+j, [a, a, a, b, b]
        u, v = a.copy(), b.copy()
        u[:108] = v[:108] = 0
        yield 'bar', i+'-'+j, [u, u, u, v, v]
    for i, a in stills.items():
        b = cv2.add(a, (55, 55, 55, 0))
        yield 'ramp', i, [cv2.addWeighted(a, 1-k/4, b, k/4, 0) for k in range(5)]
    a = np.zeros_like(a)
    b = 255-a
    yield 'flat', 'black-white', [a, a, a, b, b]
    a[:, :, 0] = 255
    b[:, :, 0:2] = 0
    yield 'flat', 'red-blue', [a, a, a, b, b]


def run(root, folder, dest):
    sets = list(cases(root))
    with dest.open('w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow('adapter group case n method pattern mae slot_mae median_ms'.split())
        for card in [1, 0]:
            with variants(folder, card, ['base', 'trial'], False) as gpus:
                for group, tag, seq in sets:
                    n = len(seq)-1
                    a, b, out = endpoints(seq)
                    timings = {k: [] for k in gpus}
                    repeat = group == 'continuous' or (group == 'ramp' and tag == 'gow')
                    for t in range(30 if repeat else 0):
                        for name in list(gpus)[::(-1)**t]:
                            ms = sum(rgba(gpus[name], a, b, n, out))
                            if t >= 6:
                                timings[name].append(ms)
                    for name, gpu in gpus.items():
                        rgba(gpu, a, b, n, out)
                        pattern = ''.join('A' if np.array_equal(x,a) else 'B' if np.array_equal(x,b) else '-' for x in out)
                        errors = [mae(cv2.cvtColor(x,cv2.COLOR_RGBA2RGB), y) for x,y in zip(out,seq[1:-1])]
                        w.writerow([card,group,tag,n,name,pattern,round(np.mean(errors),4),
                                    '/'.join(map(str,errors)),round(np.median(timings[name]),4) if repeat else ''])
                        if group == 'continuous' and card == 1:
                            mid = n//2
                            row = np.hstack([seq[mid], out[mid-1,:,:,:3]])
                            cv2.imwrite(str(folder / (tag.replace('/','-')+'-'+name+'.png')),row[:,:,::-1])
                    f.flush()
            print(card,flush=True)


if __name__ == '__main__':
    cv2.setNumThreads(2)
    run(*map(Path,sys.argv[1:]))
