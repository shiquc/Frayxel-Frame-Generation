"""Produce standalone synthetic and private replay packages outside git."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile

from tools.luma_test.build import HERE, ROOT


def package(work, private):
    if ROOT in (work, *work.parents):
        raise ValueError("Use external storage")
    name = "Frayxel-Luma-075-v1-" + ("Replay" if private else "Lite") + "-win64"
    scenes = ["pan", "layers", "fine"]
    folder = work/name
    folder.mkdir(exist_ok=True)
    files = {}
    for api in ("dxgi", "vk"):
        exe = f"list_{api}.exe"
        files[exe] = work/"build/Release"/exe
    for method in ("base", "two"):
        for api in ("d3d11", "d3d12", "vk"):
            for cmd in ("sdr", "rt"):
                exe = f"{cmd}_{api}.exe"
                files[method+"/"+exe] = work/"build/Release"/exe
            dll = "frayxel_"+("gpu" if api == "d3d11" else api)+".dll"
            files[method+"/"+dll] = work/"build"/method/"Release"/dll
    if private:
        for n in (17, 1, 19, 14, 2, 3, 7):
            scenes.append(f"clip{n}")
            path = f"samples/clip{n}.gz"
            files[path] = work/path
    records = []
    for filename, src in files.items():
        dst = folder/filename
        dst.parent.mkdir(exist_ok=True)
        shutil.copyfile(src, dst)
        records.append('{"%s","%s"}' % (filename, hashlib.sha256(dst.read_bytes()).hexdigest()))
    compiler = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    config = work/"config.cs"
    digest = hashlib.sha256()
    for file in ("Bench.cs", "Inputs.cs"):
        digest.update((HERE/file).read_bytes())
    digest.update("".join(records).encode())
    config.write_text('''using System.Collections.Generic;
partial class Bench {
    const string edition = "%s", buildId = "%s";
    static readonly string[] scenes = {"%s"};
    static readonly Dictionary<string,string> files = new Dictionary<string,string> {
%s
    };
}
''' % ("Replay" if private else "Lite", digest.hexdigest()[:16], '","'.join(scenes),
       ",\n".join(records)), encoding="utf8")
    app = "Frayxel-Luma-Test.exe"
    subprocess.run([compiler, "/nologo", "/codepage:65001", "/platform:x64", "/optimize+",
                    "/out:"+str(folder/app), HERE/"Bench.cs", HERE/"Inputs.cs", config], check=True)
    shutil.copyfile(ROOT/"LICENSE", folder/"LICENSE.txt")
    guide = (HERE/"guide.txt").read_text(encoding="utf8")
    (folder/"使用说明.txt").write_text(guide, encoding="utf-8-sig")
    archive = work/(name+".zip")
    with ZipFile(archive, "w", ZIP_DEFLATED) as z:
        for entry in [app, "使用说明.txt", "LICENSE.txt", *files]:
            z.write(folder/entry, name+"/"+entry)
    with ZipFile(archive) as z:
        if z.testzip():
            raise ValueError("Archive check failed")
    print(name, archive.stat().st_size, digest.hexdigest()[:16])


if __name__ == "__main__":
    for private in (False, True):
        package(Path(sys.argv[1]).resolve(), private)
