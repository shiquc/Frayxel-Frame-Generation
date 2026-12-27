import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from report import *
from quality import peak4
from experiments.stroke.check import save as capture
def clamp255(z):
    u=z.copy()
    u[:,:,:3]=cv.min(z[:,:,:3],np.full_like(z[:,:,:3],254))
    return u
def run():
    res=[];ticks=[]
    with ExitStack() as stack:
        devices2={c:stack.enter_context(devices(c,['base','valid'],True)) for c in [1,0]}
        for p,r,m in library.clips():
            clip=r['id']
            for k in {'4':[209],'5':[164,221],'12':[134],'18':[83],'20':[59,83]}.get(clip,[]):
                print(clip,k,flush=True)
                seq=next(library.read(p,m,[k]))[1]
                for n in (4,5,6):
                    for card,dev in devices2.items():
                        a,b=seq[0],seq[n]
                        o,u=[render(g,a,b,n) for g in dev.values()]
                        v,w=[render(g,clamp255(a),clamp255(b),n) for g in dev.values()]
                        assert np.array_equal(v,w)
                        for j,(old,new,t) in enumerate(zip(o,u,v),1):
                            eo=peak4(cv.absdiff(old,t))
                            eu=peak4(cv.absdiff(new,t))
                            gt=seq[j]
                            go=peak4(cv.absdiff(old,gt))
                            gu=peak4(cv.absdiff(new,gt))
                            d=dict(card=card,clip=clip,start=k,n=n,slot=j,pixels=eo.size,changed=cv.countNonZero(peak4(cv.absdiff(old,new))))
                            for th in (8,16,32):
                                high=eo>th;other=eu>th
                                d.update({l+str(th):int(x.sum()) for l,x in [('old',high),('new',other),('rescued',high&(eu<=2)),('introduced',other&(eo<=2))]})
                            res.append(d)
                            if (clip,k,n,j)==('20',83,6,5):
                                y,x=np.unravel_index(np.argmax(gu.astype(int)-go),go.shape)
                                print('peak',card,x,y,go[y,x],gu[y,x],eo[y,x],eu[y,x])
                                for pos in range(n+1):
                                    r0=dict(card=card,x=x,y=y,slot=pos)
                                    for tag,val in [('gt',seq[pos]),('base',o[pos-1] if pos not in (0,n) else seq[pos]),('valid',u[pos-1] if pos not in (0,n) else seq[pos])]:
                                        r0[tag]=' '.join(map(str,val[y,x,:3]))
                                    ticks.append(r0);print(r0)
                                def crop(z):return z[max(y-32,0):y+33,max(x-32,0):x+33]
                                capture(D,'peak_'+str(card),[crop(z) for z in (a,gt,old,new,b)],4)
    assert len(res)==7*12*2
    save('sensitivity',res)
    save('peak',ticks)
    out=[]
    for k,g in group(res,'card n').items():
        out.append(dict(card=k[0],n=k[1],**{tag:tot(g,tag) for tag in list(res[0])[5:]}))
        print(out[-1])
    save('sensitivity_summary',out)
run()
