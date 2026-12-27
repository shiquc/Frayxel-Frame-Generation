from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from report import *
def mapping(v):
    guards=load('guard_coverage.csv')
    matches={}
    for z in guards:
        if z['n']!='6':continue
        key=z['clip'] if z['group']!='game' else z['clip']+'_'+z['start']
        matches[z['card'],key]=z
    def med(z,key):return st.median(float(v[key]) for v in z)
    t=load('guard_scenes.csv')
    runs=load('guard_rounds.csv')
    first=load('reuse_scenes.csv')
    def pick(r):return (r['card'],r['group'],r['scene'],r['n'])
    rdata=defaultdict(list)
    for row in runs:rdata[pick(row)].append(row)
    old={pick(v):v for v in first}
    main=group([r for r in t if r['group']=='main'],'card n')
    def fmt(x):return f'{float(x):+.2f}%'
    for k,rs in main.items():
        print(*k,'ms delta median',round(st.median(float(r['total50_b'])-float(r['total50_a']) for r in rs),4),'wins',sum(float(r['total50_delta'])<0 for r in rs),'P95 worst',fmt(max(val(rs,'total95_delta'))))
    results=[]
    for row in t:
        if row['n']!='6' or row['group'] not in ('main','selected'):continue
        key=pick(row)
        cov=matches[row['card'],row['scene']]
        assert int(cov['pixels'])==int(row['width'])*int(row['height'])
        data={k:row[k] for k in ('card','scene','width','height')}
        data.update(added_pct=100*int(cov['added'])/int(cov['pixels']),added_groups_pct=100*int(cov['added_groups'])/int(cov['groups']))
        data.update({k:float(row[k]) for k in ('total50_a','total50_b','total50_delta','total95_delta','fusion50_delta','flow50_delta')})
        data.update(delta_run1=float(rdata[key][0]['total50_delta']),delta_run2=float(rdata[key][1]['total50_delta']),first_variant_vs_own_base=float(old[key]['total50_delta']))
        results.append(data)
        print('| '+' | '.join([row['card'],row['scene'],f"{data['added_pct']:.2f}%",f"{data['added_groups_pct']:.2f}%",f"{data['total50_a']:.3f} → {data['total50_b']:.3f}",fmt(data['total50_delta']),fmt(data['total95_delta']),fmt(data['delta_run1'])+' / '+fmt(data['delta_run2'])])+' |')
    save('guard_matched.csv',results)
if __name__=='__main__':mapping(None)
