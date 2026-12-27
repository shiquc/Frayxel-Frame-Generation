"""Choose unseen sources and windows using only original frames. Freeze before rendering."""
from experiments.coarse_adapt.run import *
from experiments.coarse_adapt.report import load,save
from experiments.turn_scenes.scan import RAW
from experiments.game_library.seen import lookup
LEDGER=HERE.parent/'game_library'
DEST=HERE/'results'
FILES={c:RAW/('top10'+d)/(c+'.h264') for d,cs in [
    ('a','b129474'),('g','r143596 s95922'),
    ('f','g316860 w99914 c169637'),('f/night','c191705 c374417')] for c in cs.split()}
FILES.update({c:RAW/('top10'+d)/(c+'.h264') for d,c in [('e','v42228'),('g','p114024'),('f','f126878')]})
EXTRA={'pvp':TMP/'frayxel-minecraft-081/pvp_combat.mp4','lum':TMP/'frayxel-minecraft-081/lumberjack_starter.mp4'}

def rank(seq):
    pts=np.mgrid[15:166:15,16:305:16].reshape(2,-1)[::-1].T.copy().astype(np.float32)
    q=pts.copy()
    valid=np.ones(len(pts),bool)
    for a,b in zip(seq,seq[1:]):
        q,status,err=cv.calcOpticalFlowPyrLK(a,b,q,None,winSize=(15,15),maxLevel=3)
        valid&=(status.ravel()>0)&(err.ravel()<20)
    d=(q-pts)[valid]
    if len(d)<12:return [0]*5
    v=np.median(d,axis=0)
    support=(np.linalg.norm(d-v,axis=1)<max(2.5,.38*np.linalg.norm(v))).sum()/len(pts)
    # Fraction of repeated edges, with the peak away from 0 offset.
    edge=cv.Canny(seq[2],50,110)
    repeat=max(cv.countNonZero(cv.bitwise_and(edge[:,dx:],edge[:,:-dx])) for dx in (6,10,16,24,32))/edge.size
    return [round(float(x),5) for x in [*v,support,np.linalg.norm(v)*support,repeat]]

def scan(out,files):
    out.mkdir()
    known=load(LEDGER,'tested')
    for path in files.values():
        assert path.is_file()
        assert path.stat().st_size>1000000
    with (out/'scan.csv').open('x',newline='',buffering=1) as f,(out/'sources.csv').open('x',newline='',buffering=1) as h:
        log=table(f,'clip center dx dy support score repeat')
        src=table(h,'clip frames width height fps sha256')
        for name,path in files.items():
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            prior=next((r for r in known if r['sha256']==digest),None)
            v=cv.VideoCapture(str(path))
            assert v.isOpened()
            fps=v.get(5)
            seq=[]
            count=0
            if name in EXTRA:
                count=4200 if name=='pvp' else 3000
                assert v.set(cv.CAP_PROP_POS_FRAMES,count)
            top=0
            while v.grab():
                ok,im=v.retrieve()
                assert ok
                seq=(seq+[cv.cvtColor(cv.resize(im,(320,180)),cv.COLOR_BGR2GRAY)])[-5:]
                if len(seq)==5 and count%3==1 and (not prior or lookup(prior,count-4,count)=='KNOWN_CLIP_UNCONFIRMED_RANGE'):
                    values=rank(seq)
                    top=max(top,values[3])
                    log.writerow([name,count-2,*values])
                count+=1
            v.release()
            print(name,count,top,flush=True)
            src.writerow([name,count,im.shape[1],im.shape[0],fps,hashlib.sha256(path.read_bytes()).hexdigest()])

if __name__=='__main__':
    extra=len(sys.argv)>2
    scan(Path(sys.argv[1])/('blocks' if extra else 'independent'),EXTRA if extra else FILES)
