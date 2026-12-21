"""Only modify the external D3D11 SDR experiment build."""
from pathlib import Path
import sys
from experiments.trajectory import build as builder
from experiments.flow12.build import edit


def candidate(src):
    anchor = '// Distinct entry point prevents silently using a midpoint-only shader.'
    src = edit(src, '#ifdef FX_TIMED\n'+anchor,
               Path(__file__).with_name('tile.hlsl').read_text()+'\n#ifdef FX_TIMED\n'+anchor)
    for fn in ('compose', 'composeAt'):
        signature = 'void '+fn+'(uint2 id : SV_DispatchThreadID) {'
        src = edit(src, signature, signature[:-3]+""", uint uiLane : SV_GroupIndex) {
#ifdef FX_UI_TEST
    bool protectUI = uiTile(id, uiLane);
#endif""")
    anchor = '    Candidate a, b;\n    float3 raw;\n    float2 residual = candidates(id, a, b, raw);'
    src = edit(src, anchor, """#if defined(FX_UI_TEST) && !defined(FX_TIMED_PAIR)
    [branch] if (protectUI) {
        outputImage[id] = float4(PHASE.x < 0.5 ? imageA[id].rgb : imageB[id].rgb, 1);
        return;
    }
#endif
"""+anchor)
    anchor = '    PHASE = weights[30].yz;\n    outputImage[id] = composeColor(id);'
    return edit(src, anchor, """#ifdef FX_UI_TEST
    [branch] if (protectUI) {
        float4 ca = float4(imageA[id].rgb,1), cb = float4(imageB[id].rgb,1);
        outputImage[id] = weights[30].y < 0.5 ? ca : cb;
        mirroredImage[id] = weights[0].x < 0.5 ? ca : cb;
        return;
    }
#endif
"""+anchor)


if __name__ == '__main__':
    builder.candidate = candidate
    builder.build(*(Path(p).resolve() for p in sys.argv[1:]))
