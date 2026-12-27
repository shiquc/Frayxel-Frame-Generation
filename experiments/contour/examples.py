"""Read back real-frame crops on the T600. Coordinates are used only after rendering."""
from pathlib import Path
import sys

import cv2 as cv
import numpy as np

from experiments.stroke.check import SOURCES, decode, recordings, rgba, save, variants


def shots(work, dest, methods):
    dest.mkdir(exist_ok=True, parents=True)
    with variants(work, 1, ['base', *methods], False) as gpus:
        def compare(tag, frames, slot, boxes):
            buf = np.empty((len(frames)-2,*frames[0].shape),np.uint8)
            outputs = [frames[slot]]
            for gpu in gpus.values():
                rgba(gpu, frames[0], frames[-1], len(frames)-1, buf)
                outputs.append(buf[slot-1].copy())
            for key, roi, scale in boxes:
                for method, image in zip(methods, outputs[2:]):
                    save(dest, f'{tag}-{key}-{method}', [f[roi] for f in (*outputs[:2],image)], scale)

        for tag, file, start, n, slot, boxes in [
            ('lum','lumberjack_starter',308,2,1,[
                ('bar',np.s_[662:720,516:764],1),('rim',np.s_[686:720,634:754],3)]),
            ('inv','inventory_sort_chest_storage',4565,2,1,[('strip',np.s_[661:720,516:764],1)]),
            ('pvp','pvp_combat',3906,2,1,[('aim',np.s_[336:384,616:664],5)]),
            ('pvp','pvp_combat',4091,4,3,[('score',np.s_[216:426,1153:1279],2)])]:
            v = cv.VideoCapture(str(work.parent/'frayxel-minecraft-081'/(file+'.mp4')))
            v.set(cv.CAP_PROP_POS_FRAMES,start)
            frames = [cv.cvtColor(v.read()[1],cv.COLOR_BGR2RGBA) for _ in range(n+1)]
            v.release()
            compare(tag,frames,slot,boxes)
        for tag,start,boxes in [
            ('wwe',252,[('name',np.s_[940:970,104:228],3)]),
            ('hunter',180,[('quest',np.s_[149:175,1556:1796],2)])]:
            path = next(f for k,f,_ in SOURCES if k==tag)
            frames = decode(work.parent/path,recordings())[start-180:start-175]
            compare(tag,frames,2,boxes)


if __name__ == '__main__':
    shots(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:])
