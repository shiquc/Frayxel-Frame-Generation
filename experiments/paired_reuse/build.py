import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from lab import *
from modify import shader
import subprocess as sp, shutil
def call(*args):sp.run(args,check=True)
name=sys.argv[1]
src=D/('src-'+name)
src.mkdir(exist_ok=True)
for f in sp.check_output(['git','ls-files','--','CMakeLists.txt','cmake','frayxel','native','tests','samples','experiments/native_sdr','LICENSE','PROVENANCE.md'],text=True).splitlines():
    if (src/f).is_file():continue
    (src/f).parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,src/f)
if (src/'frayxel/midpoint.hlsl').read_text(encoding='utf8')!=shader(name):
    (src/'frayxel/midpoint.hlsl').write_text(shader(name),encoding='utf8')
opts=['-D'+s for s in (SDK.parent/'CMakeCache.txt').read_text().splitlines() if s.startswith(('FX_DXC:','Vulkan_INCLUDE_DIR:','Vulkan_LIBRARY:'))]
out=D/name
call('cmake','-S',src,'-B',out,'-A','x64','-DFRAYXEL_NATIVE_SDR=ON',*opts)
call('cmake','--build',out,'--config','Release','--parallel','3')
for kind in ('std','candidate'):
    to=out/'final-host'/kind/'Release'
    to.mkdir(parents=True,exist_ok=True)
    for api in ('d3d11','d3d12','vk'):shutil.copy2(SDK/f'reader_{api}.exe',to)
    for f in (out/'Release').glob('frayxel_*.dll'):shutil.copy2(f,to)
