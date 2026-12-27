from pathlib import Path
import csv,sys,numpy as np
D=Path(__file__).resolve().parent
def rows(k):
    result=[]
    for p in (D/'full').glob('*/'+k+'.csv'):
        with p.open() as f:result+=list(csv.DictReader(f))
    return result
def pick(arr,**q):return [r for r in arr if all(r[k] in str(v).split() for k,v in q.items())]
def total(arr,k):return sum(float(r[k]) for r in arr)
def pct(a,b):return round(100*a/b,5) if b else None
def scopes(rows,card):
    a=pick(rows,card=card)
    allrows=pick(a,zone='all') if 'zone' in a[0] else a
    real=pick(allrows,group='test hd')
    out={'real':real,'hd':pick(real,group='hd'),'test':pick(real,group='test')}
    for n in [2,3,4]:out['rate'+str(n)]=pick(real,n=n)
    out['hd4']=pick(real,group='hd',n=4)
    out['others']=[r for r in real if (r['clip'],r['start']) not in [('17','68'),('3','188'),('7','272')]]
    for c in sorted(set(r['clip'] for r in real)):out['clip_'+c]=pick(real,clip=c)
    if 'zone' in a[0]:
        zones='head shoulder axe border rope'
        out['roi']=pick(a,zone=zones)
        for z in zones.split():out[z]=pick(a,zone=z)
        if any(r['zone']=='strip' for r in a):
            for z in ['thin','alpha','split']:out[z+'_strip']=pick(a,group=z,zone='strip')
    for z in ['thin','alpha','split','check']:out[z]=pick(allrows,group=z)
    for z in ['pan','bar','cut','still']:out[z]=pick(allrows,group='check',clip=z)
    return {s:t for s,t in out.items() if t}
def summarize(partial):
    rank,gates,qual,times=[rows(k) for k in ['rank','gates','quality','times']]
    if not partial:
        assert len(times)==340 and len(qual)==3*340 and len(gates)==(340+24)*14 and len(rank)==(340+24+108)*5
        assert len(set(tuple(r.values())[:6] for r in times))==len(times)
        assert len(pick(times,group='hd test',card=1))==200 and len(pick(times,group='hd test',card=0))==8
    print('counts',len(times),len(qual),len(gates),len(rank))
    def table(k,fields):
        f=(D/(('tmp-' if partial else '')+k+'.csv')).open('w',newline='')
        writer=csv.writer(f);writer.writerow(('card scope method '+fields).split())
        return writer,f
    rw,rf=table('location','frames area_pct bad_recall precision extra_recall miss_recall sse_recall total_bad hit_bad better_photo worse_photo')
    gw,gf=table('admission','bank frames changed retained_pct sse_delta_pct fixes harms saved_bad kept_fixes_pct kept_harms_pct kept_gain_pct kept_loss_pct improved worse')
    qw,qf=table('quality','frames sse_pct l1_pct bad_pct extra_pct missing_pct temporal_pct')
    for card in [1,0]:
        if not pick(times,card=card):continue
        for scope,scopeRows in scopes(rank,card).items():
            photo=pick(scopeRows,method='photo')
            for method in ['change','geo','photo','back','joint']:
                a=pick(scopeRows,method=method)
                v=lambda k:total(a,k)
                wins=sum(float(r['hit_bad'])>float(p['hit_bad'])+.001 for r,p in zip(a,photo))
                losses=sum(float(r['hit_bad'])+.001<float(p['hit_bad']) for r,p in zip(a,photo))
                rw.writerow([card,scope,method,len(a),pct(v('selected'),v('pixels')),pct(v('hit_bad'),v('bad')),pct(v('hit_bad'),v('selected')),pct(v('hit_extra'),v('extra')),pct(v('hit_missing'),v('missing')),pct(v('hit_sse'),v('sse')),int(v('bad')),round(v('hit_bad'),2),wins,losses])
        for scope,scopeRows in scopes(gates,card).items():
            for bank in ['chain','square']:
                t=pick(scopeRows,bank=bank)
                raw=pick(t,method='all')
                for method in ['all','photo','back','joint','sum','both','bothJoint']:
                    a=pick(t,method=method)
                    v=lambda k:total(a,k)
                    rel=lambda k:pct(v(k),total(raw,k))
                    assert v('gain')==v('positive')-v('negative')
                    gw.writerow([card,scope,method,bank,len(a),int(v('changed')),rel('changed'),pct(-v('gain'),v('base')),int(v('fixes')),int(v('harms')),int(v('bad_saved')),*map(rel,['fixes','harms','positive','negative']),sum(int(r['gain'])>0 for r in a),sum(int(r['gain'])<0 for r in a)])
        for scope,scopeRows in scopes(qual,card).items():
            base=pick(scopeRows,method='base')
            for method in ['both','bothJoint']:
                a=pick(scopeRows,method=method)
                qw.writerow([card,scope,method,len(a),*[pct(total(a,k)-total(base,k),total(base,k)) for k in ['sse','l1','bad','extra','missing','temporal']]])
        for n in [2,4]:
            t=pick(times,card=card,group='hd',n=n)
            if t:print(card,n,'median/p95',np.percentile([float(r['ms']) for r in t],[50,95]).round(2))
        t=pick(times,card=card,group='hd test')
        print(card,len(t),'unsupported %',pct(total(t,'unsupported'),total(t,'pixels')),'cuts',total(t,'cut'))
    rf.close();gf.close();qf.close()
    if not partial:
        t=pick(gates,card=1,group='hd test',zone='all',method='all',bank='chain')
        assert total(t,'base')==148291885361 and total(t,'changed')==34567563 and total(t,'fixes')==256327 and total(t,'harms')==972971
        assert total(pick(rank,card=1,group='hd test',zone='all',method='back'),'sse')==total(t,'base')
        print('all checks passed')
if __name__=='__main__':summarize('partial' in sys.argv)
