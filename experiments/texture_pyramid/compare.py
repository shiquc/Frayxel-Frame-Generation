"""Check replays, summarize tests with identical A/B baselines, and quantify outliers."""
from experiments.texture_pyramid import report
from experiments.texture_pyramid.layers import *

def signature(folder):
    return [r for r in load(folder,'games') if r['method'] in ('base','light')]

def compare(work):
    out=work/'layers'
    shared=signature(out)
    assert len(shared)==2560 and signature(work)==shared
    dst=report.DEST/'layers'
    dst.mkdir(exist_ok=True,parents=True)
    with patch.object(report,'NAMES',TRIAL),patch.object(report,'DEST',dst):
        report.quality(out)
        report.timing(out)
    rows=[]
    for folder,methods_ in [(work,NAMES[1:]),(out,TRIAL[2:])]:
        data=load(folder,'games')
        for (c,),g in groups(data,'card'):
            for m in methods_:
                def key(r):return (r['clip'],r['start'],r['n'],r['slot'])
                a={key(r):int(r['sse']) for r in g if r['method']=='base'}
                b={key(r):int(r['sse']) for r in g if r['method']==m}
                assert a.keys()==b.keys() and len(a)==640
                v={k:change(b[k],a[k]) or 0 for k in a}
                best,worst=min(v,key=v.get),max(v,key=v.get)
                rows.append([c,m,sum(t<0 for t in v.values()),sum(t>0 for t in v.values()),
                             sum(t < -1 for t in v.values()),sum(t>1 for t in v.values()),
                             sum(t>5 for t in v.values()),*best,v[best],*worst,v[worst]])
    save(report.DEST,'frames','card method win loss win1 loss1 loss5 best_clip start_best n_best slot_best best worst_clip start_worst n_worst slot_worst worst',rows)

if __name__=='__main__':compare(Path(sys.argv[1]))
