"""Verify the matched crops and quantify visible-region differences against the same truth."""
from experiments.texture_local.run import *

def check(root):
    out=[]
    for r in stats.read(OUT/'outer/examples.csv'):
        file='{clip}_{stage}_{kind}.png'.format(**r)
        a=cv.imread(str(root/'crops'/file))
        b=cv.imread(str(root/'outer/pictures'/file))
        truth,base,period_img,local,veto=np.hsplit(a,5)
        ref,old,outer=np.hsplit(b,3)
        assert np.array_equal(truth,ref) and np.array_equal(base,old)
        for m,v in [('base',base),('period',period_img),('local',local),('veto',veto),('outer',outer)]:
            err=cv.absdiff(v,truth)
            out.append(dict(file=file,method=m,sse=round(cv.norm(err,cv.NORM_L2SQR)),
                mae=round(err.mean(),6),bad=int((err.max(axis=2)>32).sum()),
                different=int((cv.absdiff(v,base).max(axis=2)>0).sum())))
    assert len(out)==60
    stats.save(OUT/'regions.csv',out)

if __name__=='__main__':check(Path(sys.argv[1]))
