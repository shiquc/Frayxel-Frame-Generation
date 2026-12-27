from experiments.turn_accel.probe import device,wall,pair,render,ROOT,Path,sys
from experiments.turn_accel.more import bench,rgba
from experiments.history.evaluate import clips
from experiments.camera_turn.run import review

def check(out,g,i,prev,seq):
    n=len(seq)-1
    old=pair(g,seq[0],seq[-1],n)
    new=render(g,prev,seq)
    review.crops(out,str(i),seq[n//2],old[n//2-1],new[n//2-1])

def run(work):
    out=work/'repeat'
    out.mkdir()
    with device(work,0,False) as base,device(work,0) as g:
        bench(out,base,g)
        for i,n,p,seq in wall([524,813]):
            if n==2:check(out,g,i,p,seq)
        for tag,p,seq in clips(ROOT.parent/'.test-tmp',[4],1920,'all'):
            if tag=='skyrim/304':
                check(out,g,'other304',rgba(p),[rgba(x) for x in seq])
                break

if __name__=='__main__':run(Path(sys.argv[1]))
