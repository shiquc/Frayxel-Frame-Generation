"""Load the fused shader automatically only for the isolated standard SDR engine."""
from contextlib import ExitStack
import csv
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import numpy as np

from experiments.native_sdr import hdr
from experiments.pan_luma.build import HERE,ROOT,edit
from experiments.pan_luma.probe import devices,render,pan


def run(work,release,prior):
    if ROOT in (work,*work.parents):
        raise ValueError("External build only")
    dest=work/"compat"
    dest.mkdir()
    src=(work/"gpu.cpp").read_text(encoding="utf8")
    code=(HERE/"fused.hlsl").read_text(encoding="utf8")
    marker="        loadShader(fxshader::Luma, luminance);"
    src=edit(src,marker,marker+'''
        if (bundle==&fxshader::standard && !color) {
            auto code=fxshader::compile(R"shader('''+code+''')shader",fxshader::Luma,true);
            check(device->CreateComputeShader(code->GetBufferPointer(),code->GetBufferSize(),
                nullptr,splitLuma.GetAddressOf()),"fused");
        }''')
    (dest/"gpu.cpp").write_text(src,encoding="utf8")
    shutil.copyfile(work/"CMakeLists.txt",dest/"CMakeLists.txt")
    subprocess.run(["cmake","-S",dest,"-B",dest/"build","-A","x64"],check=True)
    subprocess.run(["cmake","--build",dest/"build","--config","Release"],check=True)
    path=dest/"Release"
    path.mkdir()
    shutil.copyfile(dest/"build/Release/probe.dll",path/"frayxel_gpu.dll")
    for app in ("frayxel_rt_test","frayxel_texture_test","sdr_d3d11"):
        shutil.copyfile(release/(app+".exe"),path/(app+".exe"))
    for app in ("mixed_rt","sdr_mixed"):
        shutil.copyfile(prior/"compat/two/Release"/(app+".exe"),path/(app+".exe"))
    with (work/"compat.csv").open("x",newline="",buffering=1) as f,tempfile.TemporaryDirectory(dir=dest) as tmp:
        tmp=Path(tmp)
        wr=csv.writer(f,lineterminator="\n")
        wr.writerow("card test n sha256 status".split())
        for c in (1,0):
            for app,args in (("frayxel_rt_test",[]),("mixed_rt",[]),
                             ("frayxel_texture_test",[":frayxel-standard"]),
                             ("frayxel_texture_test",[":frayxel-performance"])):
                subprocess.run([path/(app+".exe"),*args,str(c)],check=True,timeout=120)
                wr.writerow([c,app+"".join(args),"","","pass"])
            for fmt in ("scrgb","hdr10"):
                rgb=hdr.texture(641,359)
                a=hdr.pack(rgb*13-.5 if fmt=="scrgb" else rgb,fmt)
                b=np.roll(a,15,axis=1)
                base,new=[hdr.probe(d,tmp,"d3d11",c,fmt,6,a,b) for d in (release.parent,dest)]
                if base.tobytes()!=new.tobytes():raise ValueError(fmt)
                wr.writerow([c,fmt,6,hashlib.sha256(new.tobytes()).hexdigest(),"pass"])
            with devices(work,c,["fused"]) as gpu:
                seq=pan()
                for n in range(2,7):
                    a=np.ascontiguousarray(seq[0][:359,:641])
                    b=np.ascontiguousarray(seq[1][:359,:641])
                    for kind,right in (("static",a),("motion",b)):
                        with (tmp/"in.bin").open("wb") as data:
                            a.tofile(data)
                            right.tofile(data)
                        subprocess.run([path/"sdr_mixed.exe",str(c),"641","359","rgba8",str(n),
                                        "in.bin","out.bin"],cwd=tmp,check=True,timeout=90)
                        out=(tmp/"out.bin").read_bytes()
                        expected=render(gpu["fused"],[a]*n+[right])
                        if out!=expected.tobytes() or (kind=="static" and not np.all(expected==a)):
                            raise ValueError((c,n,kind))
                        wr.writerow([c,kind,n,hashlib.sha256(out).hexdigest(),"pass"])


if __name__=="__main__":
    run(*(Path(s).resolve() for s in sys.argv[1:]))
