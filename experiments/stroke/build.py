"""Build embedded D3D11 variants from a detached copy of the 0.8.1 sources."""
import hashlib
from pathlib import Path
import subprocess as sp
import sys
import zipfile

from experiments.flow12.build import edit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REV = '3a55c085edd488c5211131b61360f08f1499797d'


def build(work, names):
    if ROOT in (work, *work.parents):
        raise ValueError('Choose a work directory outside the repository')
    work.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ROOT/'packages/Frayxel-SDK-0.8.1-D3D11-win64.zip') as z:
        dll = z.read('bin/x64/frayxel_gpu.dll')
    print('baseline', hashlib.sha256(dll).hexdigest(), flush=True)
    if not (work/'base.dll').exists() or (work/'base.dll').read_bytes() != dll:
        (work/'base.dll').write_bytes(dll)
    src = work/'src'
    dest = work/'build'
    sp.run(['git','archive','--format=zip','-o',work/'source.zip',REV,
            'CMakeLists.txt','frayxel','native','tests','cmake','LICENSE'],cwd=ROOT,check=True)
    with zipfile.ZipFile(work/'source.zip') as z:
        z.extractall(src)
    shader = src/'frayxel/midpoint.hlsl'
    original = shader.read_text(encoding='utf8')
    (work/'base.hlsl').write_bytes(original.encode())
    sp.run(['cmake','-S',src,'-B',dest,'-A','x64','-DBUILD_TESTING=OFF'],check=True)
    for name in names:
        code = (HERE/(name+'.hlsl')).read_text(encoding='utf8')
        marker = '    [branch] if (nearWhite(left, right)) {'
        trial = edit(original, marker, '#if defined(FX_STANDARD_FLOW) && !defined(FX_HDR)\n'
                     + code + '\n#endif\n' + marker)
        shader.write_bytes(trial.encode())
        sp.run(['cmake','--build',dest,'--config','Release','--target','frayxel_gpu'],check=True)
        (work/(name+'.dll')).write_bytes((dest/'Release/frayxel_gpu.dll').read_bytes())
        (work/(name+'.hlsl')).write_bytes(shader.read_bytes())


if __name__ == '__main__':
    build(Path(sys.argv[1]).resolve(), sys.argv[2:])
