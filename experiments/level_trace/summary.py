"""Aggregate by video window for image quality, by direction and track for transitions."""
from pathlib import Path
import sys
import numpy as np
from experiments.grid_shift.run import read, table
from experiments.level_trace.run import LEVELS

def percent(n,d):
    return round(100*n/d,5) if d else ''

def total(rows,k):
    return sum(int(r[k]) for r in rows)

def group_scores(tag,rows,log):
    for l in LEVELS:
        for m in [1,2]:
            q=[r for r in rows if int(r['level'])==l and int(r['mode'])==m]
            t=lambda k:total(q,k)
            diff=[int(r['sse'])-int(r['sse0']) for r in q]
            impact=[percent(d,int(r['sse0'])) for d,r in zip(diff,q)]
            top=int(np.argmin(diff))
            pct=lambda key:percent(t(key)-t(key+'0'),t(key+'0'))
            log.writerow([tag,l,m,len(q),t('labels'),t('hit'),t('repaired'),t('endpoints'),t('lost'),
                          t('regain'),t('harm'),pct('sse'),pct('l1'),pct('bad'),t('fix'),t('break'),
                          sum(d<0 for d in diff),sum(d>0 for d in diff),round(float(np.median(impact)),5),
                          min(impact),max(impact),percent(sum(diff)-diff[top],t('sse0')-int(q[top]['sse0']))])

def transitions(tag,folder,rows,log):
    stats=np.zeros((6,13),np.int64)
    for r in rows:
        if r['level']!='0' or r['mode']!='1':continue
        name='_'.join(r[k] for k in ['clip','center','rank','gap'])
        with np.load(folder/(name+'.npz')) as data:
            e=data['baseerr'].reshape(6,-1)
            ok=e<=np.maximum(2,0.8*2**np.arange(6)[:,None])
            severe=e[0]>10
            pts=data['pts']
            for l in LEVELS:
                hit=ok[l]
                final=~ok[0]
                first=final&(~hit)&ok[l+1:].all(0)
                last=(ok[l+1] if l<5 else True)&(~ok[:l+1].any(0))
                sel,state=data[f'sel{l}'],data[f'state{l}']
                outside=0
                if l==5:
                    delta=(pts[:,::-1]-pts).reshape(-1,2)[sel[state==2]]
                    v=np.abs(delta)/32
                    # Superset of local integer and half refinements, plus the horizontal extension.
                    local=np.linalg.norm(np.maximum(v-4.5,0),axis=1)
                    wide=np.linalg.norm(np.maximum(v-[10,1],0),axis=1)
                    outside=(np.minimum(local,wide)>0.8).sum()
                stats[l]+=[e.shape[1],hit.sum(),final.sum(),first.sum(),last.sum(),
                           severe.sum(),(first&severe).sum(),(last&severe).sum(),
                           (severe[sel]&(state==1)).sum(),(severe[sel]&(state==2)).sum(),
                           (state==3).sum(),outside,(last&(e[0]>20)).sum()]
    assert stats[:,3].sum()==stats[0,2]==stats[:,4].sum()
    assert stats[:,6].sum()==stats[0,5]==stats[:,7].sum()
    for l in LEVELS:log.writerow([tag,l,*stats[l]])

def main(work,out):
    out.mkdir(exist_ok=True)
    with (out/'scores.csv').open('w',newline='') as f,(out/'tracks.csv').open('w',newline='') as h:
        log=table(f,'set level mode cases labels hit repaired endpoints lost regain harm sse_pct l1_pct bad_pct fix break wins losses median_pct best_pct worst_pct without_top_pct')
        tr=table(h,'set level endpoints hit lost first_miss last_loss severe first10 last10 tried10_selected missing10_selected borderline outside5 last20')
        for folder in ['synth','game','radeon3']:
            rows=read(work/folder/'scores.csv')
            assert len(read(work/folder/'cases.csv'))==(12 if folder=='synth' else 90)
            assert len(rows)==12*sum(int(r['tracks'])>0 for r in read(work/folder/'cases.csv'))
            if folder=='synth':
                for tag in ['thin','wide']:
                    group_scores(tag,[r for r in rows if r['clip']==tag],log)
                continue
            for group in ['motion','control']:
                q=[r for r in rows if r['group']==group]
                tag=folder+'_'+group
                group_scores(tag,q,log)
                transitions(tag,work/folder,q,tr)
                if group=='motion':
                    for clip in dict.fromkeys(r['clip'] for r in q):
                        transitions(folder+'_'+clip,work/folder,[r for r in q if r['clip']==clip],tr)
                    for n in ['2','4']:
                        group_scores(tag+n,[r for r in q if r['gap']==n],log)
                    group_scores(tag+'_no_p17',[r for r in q if r['clip']!='p171636'],log)
    with (out/'regions.csv').open('w',newline='') as f:
        log=table(f,'set mode region cases pixels changed diff8 sse0 sse sse_pct fix harm')
        rows=read(work/'landing/regions.csv')
        base=[r for r in read(work/'game/scores.csv')+read(work/'synth/scores.csv') if r['level']=='0' and int(r['repaired'])]
        assert len(rows)==len(base)*2
        for b in base:
            items=[r for r in rows if all(r[k]==b[k] for k in ['clip','center','rank','gap','mode'])]
            assert len(items)==2 and total(items,'sse')==int(b['sse']) and total(items,'sse0')==int(b['sse0'])
        for tag in ['thin','wide','motion','control']:
            for mode in ['1','2']:
                for region in ['target','outside']:
                    q=[r for r in rows if tag in [r['group'],r['clip']] and r['mode']==mode and r['region']==region]
                    if not q:continue
                    t=lambda k:total(q,k)
                    log.writerow([tag,mode,region,len(q),t('pixels'),t('changed'),t('diff8'),t('sse0'),t('sse'),
                                  percent(t('sse')-t('sse0'),t('sse0')),t('fix'),t('harm')])

if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]))
