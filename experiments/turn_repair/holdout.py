"""Compare against stored matching pairs and check that the controls reproduce."""
from experiments.coarse_keep.summary import read
from experiments.coarse_keep.archive import save
from pathlib import Path
import sys

def delta(data,a,b):
    x=sum(int(r[a]) for r in data)
    return round(100*(1-sum(int(r[b]) for r in data)/x),5) if x else ''

def collect(work,out,method):
    other=read(work/('other-'+method+'.csv'))
    prev=read(work.parent/'frayxel-camera084/other-verify.csv')
    assert len(other)==len(prev)==1152
    for a,b in zip(other,prev):
        assert all(a[k]==b[k] for k in ['card','clip','start','n','slot','base','l1_base'])
        a['verify']=b['test']
    summary=[]
    for card in ('1','0'):
        rows=[r for r in other if r['card']==card]
        assert len(rows)==576
        for tag in ['*',*dict.fromkeys(r['clip'] for r in rows)]:
            data=[r for r in rows if tag=='*' or r['clip']==tag]
            assert len(data)==(576 if tag=='*' else 64)
            err=[100*(int(r['test'])-int(r['base']))/max(1,int(r['base'])) for r in data]
            worst=data[err.index(max(err))]
            summary.append([card,tag,len(data),delta(data,'base','test'),delta(data,'verify','test'),
                            delta(data,'l1_base','l1_test'),sum(x<0 for x in err),sum(x>0 for x in err),
                            round(max(err),4),worst['clip'],worst['start'],worst['n'],worst['slot']])
    save(out,'other','card id frames gain_base gain_verify l1_gain_base improved worse worst_pct clip start gap slot',summary)
    seq=read(work/('stream-'+method+'.csv'))
    prev=read(work.parent/'frayxel-accel084/stream.csv')
    assert len(seq)==len(prev)==570
    data=[]
    for i in range(0,len(seq),2):
        a,b=seq[i:i+2]
        c=prev[i]
        assert a['method']=='base' and b['method']==method and c['method']=='verify'
        assert a['frame']==b['frame']==c['frame'] and a['group']==b['group']==c['group']
        data.append(dict(group=a['group'],frame=a['frame'],diff=int(b['diff']),
            **{key+str(j):int(r[key]) for j,r in enumerate([a,b,c]) for key in ('sse','area','total','temporal')}))
    rows=[]
    for tag in ['fresh','overlap','all']:
        take=[r for r in data if r['group']==tag or tag=='all']
        for j,m in [(0,'base'),(2,'verify')]:
            err=[100*(r['total1']-r['total'+str(j)])/max(1,r['total'+str(j)]) for r in take]
            rows.append([tag,m,len(take),sum(bool(r['diff']) for r in take),
                *[delta(take,k+str(j),k+'1') for k in ('sse','area','total','temporal')],
                sum(x<0 for x in err),sum(x>0 for x in err),round(max(err),4),take[err.index(max(err))]['frame']])
    save(out,'stream','group ref batches changed_vs_base mid_gain area_gain batch_gain temporal_gain improved worse worst_batch_pct center',rows)

if __name__=='__main__':collect(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
