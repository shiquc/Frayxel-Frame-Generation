from pathlib import Path
import subprocess,shutil
from experiments.coverage.build import prepare
D=Path(__file__).resolve().parent
root=Path.cwd().resolve()
assert not D.is_relative_to(root)
src=D/'diagnostic'
if not src.exists():
    src.mkdir()
    prepare(root,src)
    for file in (root/'native').glob('*'):
        if file.is_file():shutil.copy2(file,src/'native')
s=(root/'frayxel/midpoint.hlsl').read_text(encoding='utf8')
def replace(key,change):
    global s
    assert s.count(key)==1,key
    s=s.replace(key,change)
marker='    return float4(rgb, 1);'
replace(marker,"""#if defined(FX_STANDARD_FLOW) && defined(FX_FLOW_ONLY) && defined(FX_PACK_RGB)
    float cycle = 0.5 * (a.f0.y + b.f0.y);
    float geo = saturate(0.25 * max(miss, cycle));
    float photo = max(a.f1.y, 0.5 * (residual.x + residual.y));
    rgb = float3(geo, photo, a.f1.z);
#endif
"""+marker)
cut='        float4 endpoint = float4(PHASE.x <= 0.5 ? imageA[id].rgb : imageB[id].rgb, 1);'
replace(cut,'        float4 endpoint = float4(0, 0, 0, 1);')
marker='void sprite(uint2 tile : SV_GroupID, uint2 local : SV_GroupThreadID, uint lane : SV_GroupIndex) {'
replace(marker,marker+'\n    return;')
(src/'frayxel/midpoint.hlsl').write_bytes(s.encode())
dest=D/'build'
subprocess.run(['cmake','-S',src,'-B',dest,'-A','x64','-DFRAYXEL_AUTO_PAN=ON','-DBUILD_TESTING=ON'],check=True)
subprocess.run(['cmake','--build',dest,'--config','Release','--target','frayxel_flow_probe','--parallel','4'],check=True)
