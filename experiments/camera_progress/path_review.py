"""Decompose existing T600 source readbacks on 5-frame visible tracks into mispairing versus displacement of interpolation point."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tracks import *
def norm(x):return np.linalg.norm(x,axis=-1)
def run():
    root=D.parent/'frayxel-phase084/checked1'
    table=read(Path('experiments/phase_trace/results/points.csv'))
    out=[]
    for f in sorted(root.glob('points_*.csv')):
        rows=read(f)
        c,k,z=f.stem.split('_')[1:]
        def field(data,keys):return np.array([[float(i[key]) for key in keys] for i in data])
        for j in (1,2,3):
            t=j/4
            for method in ['base','agree']:
                sides=[]
                for side in ['a','b']:
                    sub=[r for r in rows if r['method']==method and r['side']==side and r['slot']==str(j)]
                    assert [int(r['point']) for r in sub]==list(range(len(sub)))
                    point=field(sub,['ax','ay','bx','by','x','y'])
                    if side=='a':ref=point
                    else:assert np.allclose(ref,point)
                    sides.append(field(sub,['sx','sy']))
                a,b,p=ref[:,:2],ref[:,2:4],ref[:,4:]
                u,v=sides
                u0,v0=u-a,v-b
                refp=(1-t)*a+t*b
                pos=norm(p-refp)
                mid=norm((1-t)*u0+t*v0)
                span=norm(v0-u0)
                energy=(1-t)*norm(u0)**2+t*norm(v0)**2
                geo=t*(1-t)*span**2
                assert np.allclose(mid**2+geo,energy)
                ea=norm(u0);eb=norm(v0)
                check=[r for r in table if (r['clip'],r['center'],r['slot'],r['method'])==(c,k,str(j),method)]
                assert len(check)==2
                for r in check:
                    assert abs(np.median(ea if r['side']=='a' else eb)-float(r['sampled_error']))<.002
                clip=(np.abs(u-np.rint(p)).max(1)>=511.75)|(np.abs(v-np.rint(p)).max(1)>=511.75)
                good=~clip
                both=(ea>10)&(eb>10)&good
                lost=(np.maximum(ea,eb)>10)&good
                item=dict(clip=c,center=k,group=z,slot=j,method=method,total=len(a),truncated=count(clip),n=count(good),
                        far=count(lost),both=count(both),lin2=count(good&(pos<=2)),lin10=count(good&(pos>10)),
                        bothLin2=count(both&(pos<=2)),bothLin10=count(both&(pos>10)),
                        pair2=count(good&(span<=2)),pair10=count(good&(span>10)),bothPair10=count(both&(span>10)),
                        nearLinFarPair=count(good&(pos<=2)&(span>10)),farLinNearPair=count(good&(pos>10)&(span<=2)),
                        eitherLin10=count(lost&(pos>10)),eitherLin2=count(lost&(pos<=2)),cov=count(lost&(span>10)),
                        medLinear=round(np.median(pos[good]),5),medSpan=round(np.median(span[good]),5),medMid=round(np.median(mid[good]),5),
                        medGeo=round(np.median(geo[good]/np.maximum(energy[good],1e-9)),6),
                        geo=float(geo[good].sum()),energy=float(energy[good].sum()),linEnergy=float((pos[good]**2).sum()))
                out.append(item)
    assert len(out)==264//2 and sum(r['total'] for r in out)==2*1715*3
    save('path_parts',out)
    for method in ['base','agree']:
        for scope in ['all','omit19','motion','fast','old']:
            g=[r for r in out if r['method']==method and (scope=='all' or scope==r['group'] or scope=='omit19' and r['clip']!='19')]
            t=lambda k:sum(r[k] for r in g)
            med=lambda k:round(np.median([r[k] for r in g]),2)
            print(method,scope, len(g),*(k+'='+str(t(k)) for k in list(g[0])[5:22]),'weightedEnergy',round(t('geo')/t('energy'),3),round(t('linEnergy')/t('energy'),3),'medians',med('medGeo'),med('medLinear'),med('medSpan'))
if __name__=='__main__':run()
