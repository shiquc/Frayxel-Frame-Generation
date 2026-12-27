"""Only re-score original tracked locations. No estimation DLL, synthesis, parameter fitting or file changes to inputs."""
import sys,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from tracks import *
import cv2 as cv
from experiments.turn_scenes.run import frames,CLIPS
cv.setNumThreads(2)
def norm(x):return np.linalg.norm(x,axis=-1)
def peers(a,d):
    # A-only neighbourhood. Do not query the B location, truth or velocity of the point being judged.
    n=len(a)
    if n<4:return np.zeros_like(a),np.zeros(n,bool)
    ids=[];far=[]
    for first in range(0,n,128):
        dx=a[first:first+128,0:1]-a[:,0];dy=a[first:first+128,1:]-a[:,1]
        r=dx*dx+dy*dy
        # Non-overlap of the finest 21x21 tracking windows in A. Coarse optical-flow support can overlap.
        r[np.maximum(abs(dx),abs(dy))<22]=np.inf
        k=np.argpartition(r,2,axis=1)[:,:3]
        ids.append(k)
        far.append(np.take_along_axis(r,k,axis=1).max(1))
    v=d[np.vstack(ids)]
    center=np.median(v,axis=1)
    mask=(np.concatenate(far)<=64**2)&(norm(v-center[:,None,:]).max(axis=1)<=2.)
    return center,mask
def gray(x):return cv.cvtColor(x,cv.COLOR_RGBA2GRAY)
patch=np.mgrid[-6:7,-6:7][::-1].reshape(2,-1).T.copy().astype('f')
def sample(x,p):
    pts=p[:,None,:]+patch
    return cv.remap(x,pts,None,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE).astype('f')
def texture(p):
    p=p-p.mean(1)[:,None]
    return p/np.maximum(.0001,norm(p))[:,None],np.std(p,axis=1)
def check(a,m,b,pts):
    x,y=pts[:,0],pts[:,1]
    d=y-x
    v,ok=peers(x,d)
    inside=((x+v>=6)&(x+v<np.array(b.shape[::-1])-6)).all(1)
    corr=lambda p,q:np.sum(p*q,axis=1)
    A,sa=texture(sample(a,x));B,sb=texture(sample(b,x+v))
    M,sm=texture(sample(m,x+v*.5));Z,sz=texture(sample(m,x))
    return dict(three=ok,predict=norm(v-d)<=2,terrible=norm(v-d)>10,
                ab=inside&(corr(A,B)>=.8)&(np.minimum(sa,sb)>=8),
                middle=(corr(A,M)>=.8)&(sm>=8),same=(corr(A,Z)>=.8)&(sz>=8))
def run():
    rows=[]
    meta=read(Path('experiments/turn_scenes/results/inputs.csv'))
    mt={r['clip']:r for r in meta}
    plan=[r for r in read(T/'game/cases.csv') if r['group']=='motion' and int(r['tracks'])]
    assert len(plan)==59
    for c,r in mt.items():
        cases=[t for t in plan if t['clip']==c]
        assert hashlib.file_digest(CLIPS[c].open('rb'),'sha256').hexdigest()==r['sha256']
        for i,s in frames(c,{int(v['center']) for v in cases}):
            for row in [z for z in cases if int(z['center'])==i]:
                name='_'.join(row[k] for k in ('clip','center','rank','gap'))+'.npz'
                m=int(row['gap'])//2
                with np.load(T/'game'/name) as data:
                    pts=data['pts']
                res=check(gray(s[2-m]),gray(s[2]),gray(s[2+m]),pts)
                for card,src in ((1,'game'),(0,'radeon3')):
                    with np.load(T/src/name) as data:
                        assert np.array_equal(data['pts'],pts)
                        e=data['baseerr'][0]
                    for tag,subset in [('both10',e.min(1)>10),('both2',e.max(1)<=2),('other', (e.min(1)<=10)&(e.max(1)>2))]:
                        nearby=subset&res['three']
                        valid=nearby&res['ab']
                        mid=valid&res['middle']
                        result=dict(card=card,clip=c,center=i,gap=row['gap'],tag=tag,total=count(subset),three=count(nearby),
                                   accurate=count(nearby&res['predict']),wrong=count(nearby&res['terrible']),valid=count(valid),
                                   valid2=count(valid&res['predict']),valid10=count(valid&res['terrible']),
                                   middle=count(mid),same=count(valid&res['same']),midOnly=count(mid&~res['same']),
                                   sameOnly=count(valid&res['same']&~mid),bothOK=count(mid&res['predict']),midOnlyAndOK=count(mid&res['predict']&~res['same']))
                        rows.append(result)
        print(c,flush=True)
    save('independent',rows)
    assert len(rows)==59*2*3
    output=[]
    for card in (1,0):
        for scope in ['all','noPubg','gap2','gap4']+list(mt):
            for tag in ['both10','both2','other']:
                g=[z for z in rows if z['card']==card and z['tag']==tag and (scope=='all' or scope=='noPubg' and not z['clip'].startswith('p') or scope==z['clip'] or scope=='gap'+z['gap'])]
                result=dict(card=card,scope=scope,tag=tag,**{k:sum(x[k] for x in g) for k in list(g[0])[5:]})
                if scope in ['all','noPubg','gap2','gap4']:print(result)
                output.append(result)
    save('independent_summary',output)
if __name__=='__main__':run()
