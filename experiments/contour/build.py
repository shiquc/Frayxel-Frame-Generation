"""Build local contour variants in disposable, external D3D11 source trees."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

from experiments.stroke.build import build as prepare, edit

HERE = Path(__file__).resolve().parent


def build(work, name):
    folder = work/name
    prepare(folder, [])
    shader = folder/'src/frayxel/midpoint.hlsl'
    original = shader.read_text(encoding='utf8')
    marker = '    rgb = lerp(rgb, raw, fallback);'
    snippet = (HERE/('edge.hlsl' if name in ('edge','line','verify') else 'span.hlsl')).read_text(encoding='utf8')
    switches = {'edge':'', 'line':'#define REQUIRE_LINE 1\n',
                'span':'', 'joint':'#define KEEP_STROKES 1\n', 'verify':'#define VERIFY_EDGE 1\n'}
    code = marker + '\n#if defined(FX_STANDARD_FLOW) && !defined(FX_HDR)\n'
    trial = edit(original, marker, code + switches[name] + snippet + '\n#endif')
    shader.write_bytes(trial.encode())
    subprocess.run(['cmake', '--build', folder/'build', '--config', 'Release',
                    '--target', 'frayxel_gpu'], check=True)
    (work/(name+'.dll')).write_bytes((folder/'build/Release/frayxel_gpu.dll').read_bytes())
    (work/(name+'.hlsl')).write_bytes(shader.read_bytes())


if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve()
    names = sys.argv[2:]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda name: build(root, name), names))
    for ext in ('dll', 'hlsl'):
        baseline = 'base.'+ext
        data = (root/names[0]/baseline).read_bytes()
        if any((root/name/baseline).read_bytes() != data for name in names):
            raise ValueError('Inconsistent reference')
        (root/baseline).write_bytes(data)
