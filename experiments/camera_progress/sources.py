"""Endpoint-only geometry on the registration of phase_trace. Numeric raw source costs, never synthesize RGB."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from projected import *
from experiments.phase_trace.probe import scenes
from experiments.level_trace.run import track
from colors import sample
def measure(clip,k,z,slot,images,src):
    # Keep the same target queries as the saved 8-bit coordinate probe.
    data=read(D.parent/f'frayxel-phase084/checked1/points_{clip}_{k}_{z}.csv')
    def mat(side,m):return np.array([[float(r[q]) for q in ('ax','ay','bx','by','x','y','sx','sy')] for r in data if r['side']==side and r['method']==m and r['slot']==str(slot)])
    a,b,p,u=np.split(mat('a','base'),4,axis=1)
    v=mat('b','base')[:,6:];p=np.rint(p)
    t=slot*.25
    mask,xa,xb,near=lookup(src[:,0],src[:,1],p,t)
    r=record(clip,k,z,slot,'raw',a,b,u,v,p,mask,xa,xb,near)
    r['anchors_found']=len(src)
    if z=='motion':
        saved=next(i for i in read(D/'projected.csv') if i['clip']==clip and i['center']==k and i['slot']==str(slot) and i['anchors']=='endpoints')
        assert all(str(x)==saved[f] for f,x in r.items() if f not in ('anchors','anchors_found'))
    y=images[slot][p[:,1].astype(int),p[:,0].astype(int),:3].astype(float)
    pairs=[('base',u,v),('agree',mat('a','agree')[:,6:],mat('b','agree')[:,6:]),
           ('near',p-t*near,p+(1-t)*near),('tri',xa,xb),('true',a,b)]
    for name,xx,yy in pairs:
        # Same quarter-pixel reporting precision for all. Ignore RGB repair, transfer functions and blending.
        ca=sample(images[0][:,:,:3],(np.rint(xx*4)*.25).astype('f'))
        cb=sample(images[-1][:,:,:3],(np.rint(yy*4)*.25).astype('f'))
        L1=lambda x:np.abs(x).sum(1)
        SS=lambda x:(x*x).sum(1)
        d=(1-t)*SS(ca-y)+t*SS(cb-y)
        l=(1-t)*L1(ca-y)+t*L1(cb-y)
        side=(1-t)*np.max(np.abs(ca-y),axis=1)+t*np.max(np.abs(cb-y),axis=1)
        if name=='base':ref=side
        r.update({name+'_'+tag:round(float(x[mask].sum()),5) for tag,x in [('SSE',d),('L1',l),('AB',SS(ca-cb)),('bad',side>32),
                ('fix32',(ref>32)&(side<=16)),('harm32',(ref<=16)&(side>32))]})
        if name=='base':
            r.update(fullSSE=float(d.sum()),fullL1=float(l.sum()),fullAB=float(SS(ca-cb).sum()))
    return r
def summarize(rows):
    fields=[x for x in list(rows[0])[5:] if x!='anchors_found']
    groups=[]
    for tag in ['all','no19','noPubg','fast','motion','old','new']+sorted(set(r['clip'] for r in rows)):
        g=[r for r in rows if tag=='all' or tag=='no19' and r['clip']!='19' or tag=='noPubg' and not r['clip'].startswith('p') or r['group']==tag or r['clip']==tag]
        w={k:sum(float(i[k]) for i in g) for k in fields}
        a=dict(group=tag,frames=len(g),anchors=sum(int(i['anchors_found']) for i in g if i['slot']==1),
               **{k:int(w[k]) for k in ('total','covered','base_span10','near_span10','tri_span10','base_pos10','near_pos10','tri_pos10','linear10','tri_out10','tri_in10','tri_fix','tri_harm','tri_fix32','tri_harm32')})
        for key in ['SSE','L1','AB']:
            for method in ['agree','near','tri','true']:
                a[method+key]=round(100*(w[method+'_'+key]/max(1,w['base_'+key])-1),4)
            a['all'+key]=round(100*(w['tri_'+key]-w['base_'+key])/max(1,w['full'+key]),4)
        a.update(win=sum(x['tri_SSE']<x['base_SSE'] for x in g),loss=sum(x['tri_SSE']>x['base_SSE'] for x in g))
        groups.append(a)
    save('source_summary',groups)
    print(groups[0])
def main():
    result=[]
    for (c,k,z),images in scenes():
        # Exactly the archived two-input tracking rules. No middle image used in creating this coordinate set.
        pts=track(images[0],images[-1])
        if pts is None:pts=np.empty((0,2,2))
        print(c,k,z,len(pts),flush=True)
        for s in (1,2,3):
            result.append(measure(c,k,z,s,images,pts.astype('d')))
    assert len(result)==66 and sum(x['total'] for x in result)==5145
    save('source_costs',result)
    summarize(result)
if __name__=='__main__':main()
