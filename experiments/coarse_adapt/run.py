"""Run 2-D adaptive coarse extension on the original test pairs."""
from experiments.edge_interp import probe,bench
from experiments.edge_interp.probe import SOURCE_FILE,edit,Path,sys,patch,contextmanager,clips,pair,flow_grid,np
from experiments.grid_shift.run import cv, peak, table, TMP, read, CLIPS, SOURCE
from experiments.level_trace.run import coords
import hashlib

HERE=Path(__file__).parent
# stride, minimum SAD, relative acceptance, votes, sparse first stage
CONFIG={'dense':(1,.35,.8,5,0),'step':(2,.35,.8,5,0),'light':(2,.35,.8,5,1),
        'strict':(2,.55,.70,7,0),'loose':(2,.25,.85,3,0),
        'diag':(1,.35,.8,5,0),'band':(1,.35,.8,5,0),'compact':(1,.35,.8,5,1),
        'slope':(1,.35,.8,5,0),'lean':(2,.35,.8,5,1),'guard':(2,.35,.8,5,1)}

def shader(name):
    s=SOURCE_FILE.read_text(encoding='utf8')
    if name=='same':return s
    step,trigger,ratio,votes,light=CONFIG[name]
    code=(HERE/'adapt.hlsl').read_text(encoding='utf-8-sig')
    if name in ('diag','band','slope','lean','guard'):
        x,y={'diag':(10,6),'band':(8,5)}.get(name,(16,8))
        code=edit(code,'x=-16; x<=16',f'x=-{x}; x<={x}')
        code=edit(code,'y=-8; y<=8',f'y=-{y}; y<={y}')
        if name in ('slope','lean','guard'):
            code=edit(code,'abs(x)<=10 && abs(y)<=1','abs(y)<=1')
            code=edit(code,'abs(d.x)<=10 && abs(d.y)<=1','abs(d.y)<=1')
    mark='groupshared uint directionVotes;'
    s=edit(s,mark,code+'\n'+mark)
    s=edit(s,'    if (!valid) return;\n    uint plus','    uint plus')
    mark='    nextVectors[id] = cut ? CUT_MOTION.xxxx : trial;'
    s=edit(s,mark,'''    float4 offer = 0;
    if (valid && !cut) offer=propose(min(id*4.0+1.5,float2(size)-1),trial);
    offers[lane]=offer;
    GroupMemoryBarrierWithGroupSync();
    if (!valid) return;
    [branch] if (any(offer!=0)) trial=acceptOffers(trial,offer);
'''+mark)
    if name=='guard':
        # Use the high bytes of the existing ballot. Count the two horizontal
        # signs together, since a repeating texture can alias a shift in x.
        s=edit(s,'if (a + b != 0) InterlockedAdd(directionVotes, a + b);','''uint horizontal=uint(abs(trial.x)>=1.5 && abs(trial.y)<=1)
                      +uint(abs(trial.z)>=1.5 && abs(trial.w)<=1);
        InterlockedAdd(directionVotes, a+b+(horizontal<<16)+(2u<<24));''')
        s=edit(s,'minus = directionVotes >> 8;', '''minus = (directionVotes >> 8) & 255u;
    uint flatCount=(directionVotes>>16)&255u, active=directionVotes>>24;''')
        s=edit(s,'if (valid && !cut) offer=propose','if (valid && !cut && 3*flatCount<active) offer=propose')
    return (f'#define STRIDE {step}\n#define START_COST {trigger}\n#define RATIO {ratio}\n#define SUPPORT {votes}\n'
            +('#define LIGHT 1\n' if light else '')+s)

@contextmanager
def methods(out,card,names):
    with patch.object(probe,'shader',shader),probe.methods(out,card,names) as dev:
        yield dev

def scan(out,tag,card,names):
    dst=out/tag
    dst.mkdir()
    for r in read(SOURCE/'inputs.csv'):
        assert hashlib.sha256(CLIPS[r['clip']].read_bytes()).hexdigest()==r['sha256']
    with methods(out,card,names) as dev,(dst/'scan.csv').open('x',newline='',buffering=1) as f:
        log=table(f,'clip center group rank n card method cut changed5 changed0 points miss5 miss0 severe recover damage sse sse0 bad bad0')
        for c,i,group,k,s in clips():
            print(c,i,flush=True)
            for n in ([2,4] if k in (0,6,16) else [2]):
                a,b=s[2-n//2],s[2+n//2]
                ref=s[3-n//2:2+n//2]
                prev=TMP/'frayxel-level084/game'/f'{c}_{i}_{k}_{n}.npz'
                pts=np.load(prev)['pts'] if prev.exists() else np.empty((0,2,2),np.float32)
                delta=pts[:,::-1]-pts
                def err(v,l):
                    d=v.reshape(*v.shape[:2],2,2)[coords(pts,l)]-delta
                    return np.sqrt((d*d).sum(-1))
                for m,g in dev.items():
                    u=pair(g,a,b,n)
                    top=flow_grid(g,a.shape,5)
                    bottom=flow_grid(g,a.shape,0)
                    cut=top[0,0,0]>=16384
                    e=err(bottom,0)
                    if m=='base':
                        orig=u
                        parent=top
                        last=bottom
                        old=e
                        base_sse=sum(round(cv.norm(x,y,cv.NORM_L2SQR)) for x,y in zip(ref,u))
                        base_bad=sum(int((peak(x,y)>32).sum()) for x,y in zip(ref,u))
                    changes=((top!=parent).reshape(-1,2).any(1)).sum()
                    if m=='same' or cut or not changes:
                        assert np.array_equal(orig,u) and np.array_equal(parent,top) and np.array_equal(last,bottom),(m,c,i,n)
                        sse,bad=base_sse,base_bad
                    else:
                        sse=sum(round(cv.norm(x,y,cv.NORM_L2SQR)) for x,y in zip(ref,u))
                        bad=sum(int((peak(x,y)>32).sum()) for x,y in zip(ref,u))
                    log.writerow([c,i,group,k,n,card,m,int(cut),changes,((bottom!=last).reshape(-1,2).any(1)).sum(),
                                  e.size,(err(top,5)>25.6).sum(),(e>2).sum(),(e>10).sum(),
                                  ((old>10)&(e<=10)).sum(),((old<=10)&(e>10)).sum(),sse,base_sse,bad,base_bad])

if __name__=='__main__':
    out=Path(sys.argv[1])
    job=sys.argv[2]
    scan(out,job,int(sys.argv[3]),['base',*sys.argv[4:]])
