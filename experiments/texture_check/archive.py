"""Check complete paired coverage before recording any results."""
from experiments.texture_check.report import *
from experiments.texture_check.run import HERE,LEDGER,lookup

def archive(root):
    dest=HERE/'results'
    plan=[]
    extra=[]
    seen=defaultdict(set)
    first=merge(root)
    suspects={c for (_,c),v in group(first,'card clip').items() if score(v)['sse']>0}
    checked=set()
    for name,count in [('main',86),('repeat',6),('confirm',10),('city',6)]:
        folder=root if name=='main' else root/name
        manifest=read(folder/'windows.csv')
        assert len(manifest)==count
        expected=set()
        for row in manifest:
            plan.append(dict(stage=name,**row))
            c=row['clip']
            if name!='main':checked.add(c)
            i=int(row['window'])
            span=set(range(i,i+33))
            assert not seen[c]&span
            seen[c].update(span)
            for n in (2,4):
                for start in range(i,i+32,n):
                    for j in range(1,n):
                        expected.add((c,str(i),str(start),str(n),str(j)))
        for card in '10':
            source=folder/card if name=='repeat' else folder
            methods=['half4','plain','u8'] if name=='repeat' else ['half4']
            raw=[r for r in read(source/'frames.csv') if r['card']==card]
            assert len(raw)==len(expected)*(1+len(methods))
            for method in ['base',*methods]:
                assert {tuple(r[k] for k in 'clip window start n slot'.split()) for r in raw if r['method']==method}==expected
            if name!='main':
                for method in methods:
                    extra.extend(r for r in merge(folder,method,source) if r['card']==card)
    assert checked==suspects
    report(root,dest)
    save(dest/'plan.csv',plan)
    for filename,cols in [('check','card method clip'),('detail','card method clip n'),('repeat_windows','card method clip window n')]:
        save(dest/(filename+'.csv'),[dict(**dict(zip(cols.split(),key)),**score(v)) for key,v in sorted(group(extra,cols).items())])

def register():
    plan=read(HERE/'results/plan.csv')
    data=read(LEDGER)
    index={r['id']:r for r in data}
    for r in plan:
        row=index[r['clip']]
        start=int(r['window'])
        for n in (2,4):
            for i in range(start,start+32,n):
                if lookup(row,i,i+n)!='EXACT':
                    row['other_start+n']=(row['other_start+n']+f' {i}+{n}').strip()
    import io
    out=io.StringIO()
    writer=csv.DictWriter(out,fieldnames=list(data[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(data)
    check=list(csv.DictReader(io.StringIO(out.getvalue())))
    assert check==data
    for old,new in zip(read(LEDGER),check):
        assert all(new[k]==v if k!='other_start+n' else new[k].startswith(v) for k,v in old.items())
    LEDGER.write_bytes(out.getvalue().encode('utf8'))

if __name__=='__main__':
    archive(Path(sys.argv[1]))
    if '--register' in sys.argv:register()
