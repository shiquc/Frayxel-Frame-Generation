"""Generate private D3D11 builds from the same tag as the published SDK."""
from pathlib import Path
import shutil
import subprocess
import sys

from experiments.stroke.build import build as extract, edit

HERE = Path(__file__).resolve().parent


def patch(path, changes):
    src = path.read_text(encoding='utf8')
    for before, after in changes:
        src = edit(src, before, after)
    path.write_bytes(src.encode())


def build(work, names):
    extract(work, [])
    src = work/'src'
    native = src/'native'
    patch(native/'shader_variants.h', [
        ('HalfPhasePair, Count', 'HalfPhasePair, Panel, Count'),
        ('};\nstatic_assert(sizeof(variants)', '    {"classifyPanel", {}},\n};\nstatic_assert(sizeof(variants)')])
    patch(native/'gpu.cpp', [
        ('Texture halfSource;', 'Texture halfSource, panelMask;'),
        ('if (cpuImages) transfers =', '''panelMask = Texture(d, (w+31)/32, (h+31)/32, DXGI_FORMAT_R32_UINT, readWrite);
        if (cpuImages) transfers ='''),
        ('ComPtr<ID3D11ComputeShader> detectCut;', 'ComPtr<ID3D11ComputeShader> detectCut, panel;'),
        ('loadShader(fxshader::DetectCut, detectCut);', '''loadShader(fxshader::DetectCut, detectCut);
            if (!color) loadShader(fxshader::Panel, panel);'''),
        ('const size_t first = firstLevel(settings.passValue != 0);','''const size_t first = firstLevel(settings.passValue != 0);
        bool classify = !first && settings.passValue && panel && std::max(settings.width,settings.height)>400;
        if (classify) {
            run(panel.Get(), settings, (settings.width+31)/32, (settings.height+31)/32,
                frames->levels.front().luma.srv.Get(), nullptr, 3, frames->panelMask.uav.Get());
            ctx->CSSetShaderResources(5, 1, frames->panelMask.srv.GetAddressOf());
        }'''),
        ('if (pixelArt && settings.passValue) {','''if (classify) {
            ID3D11ShaderResourceView* clear = nullptr;
            ctx->CSSetShaderResources(5, 1, &clear);
        }
        if (pixelArt && settings.passValue) {''')])
    shader = src/'frayxel/midpoint.hlsl'
    original = shader.read_text(encoding='utf8')
    common = (HERE/'mask.hlsl').read_text(encoding='utf8')
    band = (HERE/'band.hlsl').read_text(encoding='utf8')
    for name in names:
        kind = {'layer':'fit','mix':'fixed'}.get(name,name)
        bands = name in ('layer','mix','line')
        code = (HERE/(kind+'.hlsl')).read_text(encoding='utf8')
        if bands:
            code = code.replace('if (panelMask[id/32])', 'if (panelMask[id/32] & (1u << (id.y & 31)))')
        point = '    rgb = lerp(rgb, raw, fallback);'
        trial = edit(original,'float difference(float3 a, float3 b) {',
                     (band if bands else common)+'\nfloat difference(float3 a, float3 b) {')
        trial = edit(trial, point, point+'\n#if defined(FX_STANDARD_FLOW) && !defined(FX_HDR)\n'
                     +code+'\n#endif')
        shader.write_bytes(trial.encode())
        subprocess.run(['cmake','--build',work/'build','--config','Release',
                        '--target','frayxel_gpu'],check=True)
        shutil.copy2(work/'build/Release/frayxel_gpu.dll',work/(name+'.dll'))
        shutil.copy2(shader,work/(name+'.hlsl'))


if __name__ == '__main__':
    build(Path(sys.argv[1]).resolve(),sys.argv[2:])
