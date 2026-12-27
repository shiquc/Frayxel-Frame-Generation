"""Reclassify stored v0.8.4 trajectory errors by direction and joint recovery. No rendering."""
import numpy as np,csv
from pathlib import Path
D=Path(__file__).resolve().parent
T=D.parent/'frayxel-level084'
def read(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def save(name,rows):
    with (D/(name+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def count(z):return int(z.sum())
def main():
    out=[]
    for card,s in [(1,'game'),(0,'radeon3')]:
        root=T/s
        for r in read(root/'cases.csv'):
            if not int(r['tracks']) or r['group']!='motion': continue
            key='_'.join(r[k] for k in ('clip','center','rank','gap'))
            with np.load(root/(key+'.npz')) as a:
                pts=a['pts'];n=len(pts)
                e=a['baseerr'];assert e.shape==(6,n,2)
                delta=pts[:,1]-pts[:,0]
                tol=np.maximum(2,0.8*2**np.arange(6))[:,None,None]
                miss=e>tol; big=e[0]>10;lost=miss[0]; good=~lost
                sev=big.any(1); both=big.all(1)
                paired=big & good[:,::-1]
                row=dict(card=card,clip=r['clip'],center=r['center'],gap=r['gap'],tracks=n,severe=count(big),
                         sevTracks=count(sev),both10=count(both),both2=count(lost.all(1)),one2=count(lost.sum(1)==1),
                         opposite2=count(paired),opp2to10=count(big&lost[:,::-1]&~big[:,::-1]),
                         early=count(big&miss[:5].all(0)),oppositeBothLostEarly=count(both&miss[:5].all((0,2))),
                         pairedLostEarly=count(paired&miss[:5].all(0)))
                vv=abs(delta)/32
                beyond=np.minimum(np.linalg.norm(np.maximum(vv-4.5,0),axis=1),np.linalg.norm(np.maximum(vv-[10,1],0),axis=1))>0.8
                row.update(outside=count(big&beyond[:,None]),outsideBoth=count(both&beyond))
                m=a['state0'];sel=a['sel0']
                assert len(sel)==2*n
                row.update(untried=count(big.ravel()[sel]&(m==2)))
                for l in range(5,-1,-1):
                    for mode in (1,2):
                        z=a[f'err{l}_{mode}']
                        row[f'back{l}_{mode}']=count(big&(z<=2))
                        row[f'joint{l}_{mode}']=count(both&(z<=2).all(1))
                out.append(row)
    save('track_pairs',out)
    for c in (1,0):
        for tab in ('all','gap2','gap4','without_pubg','p131371','p171636','each'):
            r=[x for x in out if x['card']==c and (tab in ('all','each') or tab=='gap'+x['gap'] or tab==x['clip'] or (tab=='without_pubg' and not x['clip'].startswith('p')))]
            if tab=='each':
                for g in sorted(set(z['clip'] for z in r)):
                    h=[z for z in r if z['clip']==g];print(g,*[sum(x[k] for x in h) for k in ('severe','both10','opposite2','outside','early')])
                continue
            t=lambda k:sum(x[k] for x in r)
            if tab=='all': assert len(r)==59 and t('tracks')==54944 and t('severe')==(8847 if c else 8862)
            print(c,tab,len(r),*(str(k)+'='+str(t(k)) for k in list(r[0])[4:18]))
            if tab=='all':print('recovered on each preexisting intervention',[(k,t(k)) for k in list(r[0])[18:]])
if __name__=='__main__':main()
