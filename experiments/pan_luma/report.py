"""Reproduce paired changes. Keep real video, procedural motion and translated stills separate."""
from pathlib import Path
import sys
from collections import defaultdict
import numpy as np
from experiments.pan_luma.build import HERE
from experiments.pan_luma.real import load
from experiments.pan_luma.follow import fast


def paired(rows, m, ref="base"):
    def get(name):
        return np.array([[int(r[name][k]) for k in ("sse","l1","edge","temporal")] for r in rows],np.int64)
    a,b=get(ref),get(m)
    ok=a[:,0]>0
    if np.any(b[~ok,0]): raise ValueError("Lost exact output")
    change=(b[ok,0]/a[ok,0]-1)*100
    print(m,ref,len(rows),"SSE L1 edge temporal %",np.round((b.sum(0)/a.sum(0)-1)*100,4),
          "improved/worse >1 >5 worst%",(change<0).sum(),(change>0).sum(),
          (change>1).sum(),(change>5).sum(),round(change.max(),4))


def quality(root,card):
    ranks={(a["clip"],a["start"]) for name in ("windows","adjacent")
           for a in load(root/(name+".csv")) if fast(a)}
    assert len(ranks)==74
    data=defaultdict(dict)
    for folder,tag in ((root,"real"),(root,"follow"),(root/"verify","check-verify"),(root/"split","check-split"),
                       (root/"fused","check-fused")):
        for r in load(folder/f"{tag}-{card}.csv"):
            key=(r["clip"],r["start"],r["n"])
            assert r["method"] not in data[key] and r["card"]==str(card)
            data[key][r["method"]]=r
    assert len(data)==652
    for group in ("2","4","fast"):
        rows=[r for k,r in data.items() if k[2]==group or group=="fast" and k[2]=="4" and k[:2] in ranks]
        assert len(rows)=={"2":291,"4":361,"fast":74}[group]
        print(card,group)
        for m in ("two","verify","split","fused"):
            paired(rows,m)
        for m in ("guard","verify"):
            print(m,"different to two",sum(int(r[m]["versus_two"])!=0 for r in rows))
    sweeps=defaultdict(dict)
    for folder in (root,root/"verify",root/"split",root/"fused"):
        for r in load(folder/f"sweep-{card}.csv"):
            case=sweeps[r["clip"],r["dx"],r["dy"]]
            m=r["method"]
            if m in case: assert m=="two" and case[m]==r
            case[m]=r
    for pattern in (True,False):
        cases=[r for k,r in sweeps.items() if (k[0]=="pattern")==pattern]
        assert len(cases)==(94 if pattern else 64)
        print(card,"pattern" if pattern else "translated")
        for m in ("two","verify","split","fused"):
            paired(cases,m)
        for m in ("guard","verify","strict","split","fused"):
            paired(cases,m,"two")
    for m in ("verify","split","fused"):
        diag=load(root/m/f"{m}-{card}.csv")
        for r in diag:
            if r["level"]=="5" and r["method"] in ("ref","two",m):
                print(card,m,"original target",r["method"],r["sse"],r["changed"])


def timings(path,m,count=24):
    groups=defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    for r in load(path):
        t=groups[r["card"],r["n"],r["clip"]=="pattern"][r["method"]][r["clip"],r["start"]]
        assert int(r["round"])==len(t)
        t.append(float(r["flow_ms"])+float(r["fusion_ms"]))
    for key,group in groups.items():
        order=sorted(group["base"])
        expected = (4 if key[0]=="0" else 2) if count==96 else (2 if key[2] else 11)
        assert len(order)==expected
        t=np.array([[group[x][i] for i in order] for x in ("base","two",m)])
        assert t.shape==(3,len(order),count) and (t>0).all()
        if count==96:
            for idx,scene in enumerate(order):
                print(key,scene,"P50/P95 ms",np.round(np.percentile(t[:,idx,:],(50,95),axis=1),4))
        print(key,m,"P50/P95 ms (base two candidate)",np.round(np.percentile(t,(50,95),axis=(1,2)),4))
        for q in (50,95):
            a,b,c=np.percentile(t,q,axis=2)
            print(q,"two/base candidate/base candidate/two %",
                  np.round((np.median([b/a,c/a,c/b],axis=1)-1)*100,3),
                  "faster than base",(c<a).sum())


if __name__=="__main__":
    root=Path(sys.argv[1]) if len(sys.argv)>1 else HERE/"results"
    for card in (1,0):
        quality(root,card)
    for m in ("verify","split","fused"):
        timings(root/m/f"time-{m}.csv",m)
    timings(root/"verify/repeat.csv","verify",64)
    timings(root/"fused/repeat.csv","fused",96)
    tests=load(root/"fused/compat.csv")
    assert len(tests)==32 and all(r["status"]=="pass" for r in tests)
    print("compat",len(tests))
