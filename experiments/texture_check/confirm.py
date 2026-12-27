"""Use extra time spans on sources with higher total error, no retuning."""
from experiments.texture_check.run import *
from experiments.texture_check.report import read as rows
def select(root,work,ids):
    work.mkdir()
    windows0=rows(root/'windows.csv')
    src={}
    with (work/'windows.csv').open('x',newline='',encoding='utf8') as f:
        log=table(f,'clip game mode window history')
        for path,row,mode in clips():
            c=row['id']
            if c not in ids:continue
            exclude=[int(r['window']) for r in windows0 if r['clip']==c]
            count=int(row['frames'])
            starts=[]
            for frac in ([.5] if count<260 else [.125,.5,.875]):
                center=int(count*frac)-16
                choices=sorted((j for j in range(count-32) if all(abs(j-k)>32 for k in starts+exclude)),key=lambda j:abs(j-center))
                start=next((j for j in choices if abs(j-center)<count//12 and lookup(row,j,j+32).startswith('KNOWN')),choices[0])
                starts.append(start)
                log.writerow([c,row['game'],mode,start,lookup(row,start,start+32)])
            src[c]=(path,mode,sorted(starts))
    assert len(src)==len(ids)
    return src

def confirm(root,work,ids):
    src=frozen(work,work.name,ids) or select(root,work,ids)
    with ExitStack() as stack:
        dev={c:stack.enter_context(devices(TMP/'frayxel-pack084',c,['base','half4'])) for c in (1,0)}
        run(work,src,dev)
if __name__=='__main__':confirm(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])
