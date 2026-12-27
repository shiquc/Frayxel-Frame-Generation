"""Check identity, cut policy and odd dimensions on the final experimental DLLs."""
from pathlib import Path
import sys

import numpy as np

from experiments.side11.bench import variants, rgba


def sanity(work, methods):
    rng = np.random.default_rng(8)
    for card in (1, 0):
        with variants(work, card, methods, False) as gpus:
            for h,w in ((721,1281),(540,960)):
                image = rng.integers(0,256,(h,w,4),dtype=np.uint8)
                image[:,:,3] = 255
                black = np.zeros_like(image)
                black[:,:,3] = 255
                white = np.full_like(image,255)
                for m,g in gpus.items():
                    for n in (2,4):
                        dst = np.empty((n-1,h,w,4),np.uint8)
                        rgba(g,image,image,n,dst)
                        assert np.all(dst==image), (card,m,n,'identity')
                        rgba(g,black,white,n,dst)
                        for j,frame in enumerate(dst,1):
                            assert np.array_equal(frame,black if 2*j<=n else white), (card,m,n,j,'cut')
                print(card,w,h,'identity and cut OK')


if __name__=='__main__':
    sanity(Path(sys.argv[1]),['base',*sys.argv[2:]])
