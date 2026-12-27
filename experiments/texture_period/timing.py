"""Check timing stability in reverse device order, one device at a time."""
from experiments.texture_period.run import *

def timed(work):
    path=work/'timing'
    path.mkdir()
    for c in (0,1):
        with open_dev(work,c,['base','period']) as g:
            bench(path,{c:g},'period',OUT/'timing')

if __name__=='__main__':timed(Path(sys.argv[1]))
