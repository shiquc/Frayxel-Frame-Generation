"""Build isolated SDR donor tests against the same release as stroke and panel."""
from pathlib import Path
import subprocess
import sys

from experiments.stroke.build import build as prepare, edit

HERE = Path(__file__).resolve().parent


def build(work, names):
    prepare(work, [])
    shader = work/'src/frayxel/midpoint.hlsl'
    original = shader.read_text(encoding='utf8')
    # Keep the location used by the bilinear fetch, including subpixel adjustment.
    original = edit(original, 'struct Candidate {', 'struct Candidate {\n    float2 origin;')
    original = edit(original, '    c.rgb = colorAt(samplePos, reverse);',
                    '    c.origin = samplePos;\n    c.rgb = colorAt(samplePos, reverse);')
    for name in names:
        marker = '    float2 residual = repairPair(a, b, difference(left, right));'
        if name == 'late':
            marker = '    rgb = lerp(rgb, raw, fallback);'
            code = (HERE/'late.hlsl').read_text(encoding='utf8')
            insert = marker + '\n#if defined(FX_STANDARD_FLOW) && !defined(FX_HDR)\n' + code + '\n#endif'
        elif name in ('source', 'guard'):
            code = (HERE/'sample.hlsl').read_text(encoding='utf8')
            code = ('#define CHECK_TARGET 1\n' if name == 'guard' else '') + code
            insert = '#ifndef FX_HDR\n' + code + '\n#endif\n' + marker
        else:
            raise ValueError(name)
        trial = edit(original, marker, insert)
        shader.write_bytes(trial.encode())
        subprocess.run(['cmake', '--build', work/'build', '--config', 'Release',
                        '--target', 'frayxel_gpu'], check=True)
        (work/(name+'.dll')).write_bytes((work/'build/Release/frayxel_gpu.dll').read_bytes())
        (work/(name+'.hlsl')).write_bytes(shader.read_bytes())


if __name__ == '__main__':
    build(Path(sys.argv[1]).resolve(), sys.argv[2:])
