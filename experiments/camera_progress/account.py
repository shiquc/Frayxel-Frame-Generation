"""Account for pre-existing phase scans and for source-color cancellation. No new RGB generation."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tracks import *
def rel(a,b):return round(100*(a/b-1),5) if b else None
def cost():
    v=read(D/'source_costs.csv')
    out=[]
    for tag in ['all','no19','noPubg','fast','old','motion','new']+sorted(set(r['clip'] for r in v)):
        g=[r for r in v if tag=='all' or tag=='no19' and r['clip']!='19' or tag=='noPubg' and not r['clip'].startswith('p') or tag==r['group'] or tag==r['clip']]
        item=dict(scope=tag,n=len(g))
        def val(r,m):
            t=int(r['slot'])/4
            e=lambda k:float(r[m+'_'+k]) if m!='full' else float(r['full'+k])
            return e('SSE')-t*(1-t)*e('AB')
        for m in ['base','agree','near','tri','true','full']:
            item[m]=sum(val(r,m) for r in g)
        for m in ['agree','near','tri','true']:
            item[m+'Pct']=rel(item[m],item['base'])
        item.update(fullTri=rel(item['full']-item['base']+item['tri'],item['full']),
                    wins=sum(val(r,'tri')<val(r,'base') for r in g),losses=sum(val(r,'tri')>val(r,'base') for r in g))
        out.append(item)
    save('cancellation',out)
def phase():
    v=read(Path('experiments/phase_trace/results/phase.csv'))
    out=[]
    for card in ('1','0'):
        scan=read(D.parent/f'frayxel-phase084/checked{card}/scan.csv')
        x={(r['clip'],r['center'],r['group'],int(r['slot']),r['method'],int(r['tick'])):int(r['sse']) for r in scan}
        assert len(x)==66*2*21
        for r in v:
            if r['card']!=card:continue
            key=r['clip'],r['center'],r['group'],int(r['slot'])
            d=dict(card=card,clip=key[0],center=key[1],group=key[2],slot=key[3],nominal=int(r['nominal']),tracked=int(r['tracked']))
            for m in ['base','agree']:
                for st,field in [('N','nominal'),('T','tracked'),('O','best_'+m)]:
                    t=int(r[field])//5
                    d[m+st]=x[(*key,m,t)]
                assert abs(100*(d[m+'T']/d[m+'N']-1)-float(r['retime_'+m]))<.00001
            out.append(d)
    save('timing_replay',out)
    groups=[]
    for c in ('1','0'):
        for tag in ['all','no19','noPubg','fast','old','motion','new']+sorted(set(r['clip'] for r in v)):
            g=[r for r in out if r['card']==c and (tag=='all' or tag=='no19' and r['clip']!='19' or tag=='noPubg' and not r['clip'].startswith('p') or tag==r['group'] or tag==r['clip'])]
            t=lambda k:sum(i[k] for i in g)
            a=dict(card=c,scope=tag,n=len(g),same=sum(i['nominal']==i['tracked'] for i in g),search=rel(t('agreeN'),t('baseN')))
            for m in ('base','agree'):
                a[m+'Track']=rel(t(m+'T'),t(m+'N'));a[m+'Best']=rel(t(m+'O'),t(m+'N'))
                a[m+'Win']=sum(i[m+'T']<i[m+'N'] for i in g)
                a[m+'Loss']=sum(i[m+'T']>i[m+'N'] for i in g)
                a[m+'Worst']=max(rel(i[m+'T'],i[m+'N']) for i in g)
            a['joint']=rel(t('agreeT'),t('baseN'))
            groups.append(a)
    save('timing_summary',groups)
if __name__=='__main__':cost();phase()
