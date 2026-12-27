"""Additional fixed windows, excluding those used to screen the candidates."""
from pathlib import Path
import sys
from experiments.turn_repair.run import old,devices
from experiments.pan_luma.real import clips,load
from experiments.coarse_keep.summary import read
from experiments.coarse_keep.archive import save
from experiments.turn_repair.holdout import delta

def evaluate(work):
    path=old.ROOT/'experiments/pan_luma/results'
    rows=load(old.ROOT/'docs/benchmarks/balanced/results/quality.csv')
    skip={(r['clip'],int(r['start'])) for r in rows if r['clip'] not in ('size','hdr')}
    windows={(r['clip'],int(r['start'])):r['group'] for r in load(path/'windows.csv')}
    chosen=set(windows)-skip
    assert len(chosen)==265
    with devices(work,1,['base','flat']) as dev,(work/'transfer.csv').open('x',newline='',buffering=1) as f:
        w=old.table(f,'group clip start slot base test diff')
        for k,(c,s,seq) in enumerate(clips(old.ROOT.parent/'.test-tmp',path,chosen)):
            if k%25==0:print(c,k,flush=True)
            a,b=[old.pair(d,seq[0],seq[4],4) for d in dev.values()]
            for j in (1,2,3):
                w.writerow([windows[c,s],c,s,j,*[round(old.cv.norm(x[j-1],seq[j],old.cv.NORM_L2SQR)) for x in (a,b)],
                            int(old.cv.norm(a[j-1],b[j-1],old.cv.NORM_L1))])

def collect(work,out):
    data=read(work/'transfer.csv')
    assert len(data)==795
    rows=[]
    for tag in ('all','ranked','control'):
        batch=[r for r in data if tag=='all' or r['group']==tag]
        e=[100*(int(r['test'])-int(r['base']))/max(1,int(r['base'])) for r in batch]
        worst=batch[e.index(max(e))]
        rows.append([tag,len(batch),sum(int(r['diff'])!=0 for r in batch),delta(batch,'base','test'),
                    sum(x<0 for x in e),sum(x>0 for x in e),sum(x>1 for x in e),round(max(e),4),worst['clip'],worst['start'],worst['slot']])
    save(out,'transfer','group frames changed gain improved worse over1 worst_pct clip start slot',rows)

if __name__=='__main__':
    if len(sys.argv)==2:evaluate(Path(sys.argv[1]))
    else:collect(Path(sys.argv[1]),Path(sys.argv[2]))
