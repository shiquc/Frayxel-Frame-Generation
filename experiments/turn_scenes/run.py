"""T600 and AMD. Rank windows with the original inputs before either GPU is run."""
from experiments.turn_scenes.scan import *
from experiments.turn_repair.run import devices,old,shader
from experiments.coarse_keep.archive import save
from contextlib import ExitStack

HERE=Path(__file__).resolve().parent

def choose(out):
    picks=[]
    sources=[]
    for name in CLIPS:
        if name=='v43214':continue
        folder=out/'new' if name in ['v10035','jin','f126878'] and (out/'new').is_dir() else out
        info=next(r for r in read(folder/'sources.csv') if r['clip']==name)
        assert int(info['frames'])>100
        sources.append([name,info['sha256'],info['width'],info['height'],info['fps'],info['frames']])
        pool=[r for r in read(folder/'scan.csv') if r['clip']==name]
        taken=[]
        for group,ordered,n in [('motion',sorted(pool,key=lambda r:-float(r['score'])),16),
                                ('control',sorted(pool,key=lambda r:abs(float(r['dx']))+abs(float(r['dy']))),4)]:
            count=0
            for r in ordered:
                i=int(r['center'])
                if any(abs(i-j)<(8 if name=='v10035' else 18) for j in taken):continue
                picks.append([name,group,i,r['dx'],r['dy'],r['support'],r['score']])
                taken.append(i)
                count+=1
                if count==n:break
            assert count==n,(name,count)
    save(out,'picks','clip group center dx dy support score',picks)
    save(out,'inputs','clip sha256 width height fps frames',sources)

def frames(name,centers):
    cap=cv.VideoCapture(str(CLIPS[name]))
    pos=0
    try:
        if name=='jin':
            pos=14000
            assert cap.set(cv.CAP_PROP_POS_FRAMES,pos)
        for i in sorted(centers):
            while pos<i-2:
                assert cap.grab()
                pos+=1
            assert pos==i-2
            seq=[cv.cvtColor(cap.read()[1],cv.COLOR_BGR2RGBA) for _ in range(5)]
            pos+=5
            yield i,seq
    finally:cap.release()

def capture(out,tag,ref,a,b):
    h,w=ref.shape[:2]
    rw,rh=240,152
    def err(x):return np.sum(cv.absdiff(x,ref).astype(np.float32)**2,axis=2)
    d=err(a)-err(b)
    area=cv.boxFilter(d,-1,(rw,rh),normalize=False)
    core=area[rh//2:h-rh//2,rw//2:w-rw//2]
    pos=np.unravel_index(abs(core).argmax(),core.shape)
    y,x=map(int,pos) if core[pos] else (h//2-rh//2,w//2-rw//2)
    roi=np.s_[y:y+rh,x:x+rw]
    old.compare(out,tag,[ref,a,b],(x,y,rw,rh))
    context=cv.resize(cv.cvtColor(ref,cv.COLOR_RGBA2BGR),(640,360),interpolation=cv.INTER_AREA)
    cv.rectangle(context,(round(x*640/w),round(y*360/h)),(round((x+rw)*640/w),round((y+rh)*360/h)),(0,225,255),2)
    cv.imwrite(str(out/(tag+'-view.jpg')),context)
    return [x,y,*[round(cv.norm(ref[roi],im[roi],cv.NORM_L2SQR)) for im in [a,b]]]

def run(out):
    build=TMP/'frayxel-local084'
    assert shader('flat')==(build/'flat.hlsl').read_text(encoding='utf8')
    picks=read(out/'picks.csv')
    imgs=out/'crops'
    imgs.mkdir()
    with ExitStack() as stack:
        dev={k:stack.enter_context(devices(build,k,['base','flat'])) for k in (1,0)}
        f=stack.enter_context((out/'pairs.csv').open('x',newline='',buffering=1))
        log=table(f,'clip group center n card slot base flat l1_base l1_flat diff')
        h=stack.enter_context((out/'boxes.csv').open('x',newline='',buffering=1))
        crops=table(h,'tag x y base flat')
        for name in dict.fromkeys(r['clip'] for r in picks):
            selected={int(r['center']):r['group'] for r in picks if r['clip']==name}
            print(name,flush=True)
            for i,seq in frames(name,selected):
                for n in (2,4):
                    for card,gpus in dev.items():
                        left,right=seq[2-n//2],seq[2+n//2]
                        a,b=[old.pair(d,left,right,n) for d in gpus.values()]
                        for j in range(1,n):
                            gt=seq[2-n//2+j]
                            x,y=a[j-1],b[j-1]
                            diff=int(cv.norm(x,y,cv.NORM_L1))
                            log.writerow([name,selected[i],i,n,card,j,*[round(cv.norm(gt,z,metric)) for metric in (cv.NORM_L2SQR,cv.NORM_L1) for z in (x,y)],diff])
                            if card==1 and (diff or (j==n//2 and i==next(iter(selected)))):
                                tag=f'{name}-{i}-{n}-{j}'
                                crops.writerow([tag,*capture(imgs,tag,gt,x,y)])

if __name__=='__main__':
    path=Path(sys.argv[1])
    if len(sys.argv)==2:choose(path)
    else:run(path)
