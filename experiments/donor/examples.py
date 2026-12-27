"""Save matched real, release and experimental crops for local inspection."""
from pathlib import Path
import sys

import cv2 as cv
import numpy as np

from experiments.stroke.check import SOURCES, decode, recordings, rgba, save, variants


def examples(work, out, method):
    out.mkdir(exist_ok=True, parents=True)
    with variants(work, 1, ['base', method], False) as g:
        def compare(key, seq, j, crop, scale):
            buf = np.empty((len(seq)-2, *seq[0].shape), np.uint8)
            crops = [seq[j][crop]]
            for device in g.values():
                rgba(device, seq[0], seq[-1], len(seq)-1, buf)
                crops.append(buf[j-1][crop].copy())
            save(out, method+'-'+key, crops, scale)

        v = cv.VideoCapture(str(work.parent/'frayxel-minecraft-081/lumberjack_starter.mp4'))
        for start in (308, 607):
            v.set(cv.CAP_PROP_POS_FRAMES, start)
            seq = [cv.cvtColor(v.read()[1],cv.COLOR_BGR2RGBA) for _ in range(3)]
            compare('bar-'+str(start+1), seq, 1, np.s_[662:720,516:764], 1)
            if start == 607:
                compare('slots-608', seq, 1, np.s_[690:720,650:735], 4)
        v.release()
        frames = decode(work.parent/next(f for tag,f,_ in SOURCES if tag=='wwe'), recordings())
        compare('name-290', frames[108:113], 2, np.s_[943:968,100:230], 3)
        compare('detail-290', frames[108:113], 2, np.s_[945:965,144:203], 5)
        del frames
        frames = decode(work.parent/next(f for tag,f,_ in SOURCES if tag=='hunter'), recordings())
        compare('quest-182', frames[:5], 2, np.s_[149:175,1556:1796], 2)


if __name__ == '__main__':
    examples(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
