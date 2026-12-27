"""Sparse post-pass. Compile only in an external 0.8.1 source copy."""
from pathlib import Path
import shutil
import subprocess
import sys
from experiments.stroke.build import build as extract, edit
from experiments.panel.build import patch, HERE


def build(work, names):
    wide = all(m in ('wide','still') for m in names)
    if not wide and set(names) & {'wide','still'}:
        raise ValueError('Build 64-wide and 32-wide kernels separately')
    folder = work/('broad' if wide else 'post')
    extract(folder, [])
    for ext in ('dll','hlsl'):
        p = work/('base.'+ext)
        if not p.exists():
            shutil.copy2(folder/p.name,p)
        assert p.read_bytes()==(folder/p.name).read_bytes()
    src = folder/'src'
    patch(src/'native/shader_variants.h', [
        ('HalfPhasePair, Count', 'HalfPhasePair, Panel, Count'),
        ('};\nstatic_assert(sizeof(variants)', '    {"panel", {{"FX_PIXEL_ART", "1"}}},\n};\nstatic_assert(sizeof(variants)')])
    patch(src/'native/gpu.cpp', [
        ('ComPtr<ID3D11ComputeShader> detectCut;', 'ComPtr<ID3D11ComputeShader> detectCut, panel;'),
        ('loadShader(fxshader::DetectCut, detectCut);', '''loadShader(fxshader::DetectCut, detectCut);
            if (!color) loadShader(fxshader::Panel, panel);'''),
        ('        unbindImages();', '''        if (panel && !times && !first && !packed && !pixelArt && settings.passValue) {
            Settings cfg{settings.width,settings.height,0,multiplier,{}};
            for (UINT i=0; i<multiplier-1; ++i)
                if (outputs[i]) cfg.passValue |= 1u << (4+i);
            if (multiplier>2) ctx->CSSetUnorderedAccessViews(4,multiplier-2,outputs+1,nullptr);
            run(panel.Get(),cfg,(settings.width+31)/32,(settings.height+31)/32,
                frames->levels.front().luma.srv.Get(),frames->levels.front().flow.srv.Get(),2,outputs[0]);
            if (multiplier>2) {
                ID3D11UnorderedAccessView* empty[FX_MAX_OUTPUTS-1]{};
                ctx->CSSetUnorderedAccessViews(4,multiplier-2,empty,nullptr);
            }
        }
        unbindImages();''')])
    if wide:
        patch(src/'native/gpu.cpp', [('panel.Get(),cfg,(settings.width+31)/32','panel.Get(),cfg,(settings.width+63)/64')])
    shader = src/'frayxel/midpoint.hlsl'
    original = shader.read_text(encoding='utf8')
    for name in names:
        kind = 'sparse' if name in ('veto','plain','wide','still') else name
        code = (HERE/(kind+'.hlsl')).read_text(encoding='utf8')
        if name in ('veto','plain','wide','still'):
            code = code[:code.index('        bool stroke')] + (HERE/('wide.hlsl' if wide else 'veto.hlsl')).read_text(encoding='utf8') + code[code.index('        float3 basis'):]
        if wide:
            code = edit(code,'int2(tile*32)+int2(2,','int2(tile*uint2(64,32))+int2(8,')
            code = edit(code,'int2(9,0)','int2(22,0)')
            code = edit(code,'int2(18,0)','int2(44,0)')
            code = edit(code,'p.x+18','p.x+44')
            code = edit(code,'tile*32+uint2(lane%32,lane/32)','tile*uint2(64,32)+uint2(lane,0)')
            code = edit(code,'topLine)+lane/32','topLine)')
            code = edit(code,'y+=2','++y')
        if name in ('plain','still'):
            code = edit(code,'raw + t*trust*moving','raw')
        shader.write_bytes((original+'\n#ifdef FX_PIXEL_ART\n'+code+'\n#endif\n').encode())
        subprocess.run(['cmake','--build',folder/'build','--config','Release',
                        '--target','frayxel_gpu'],check=True)
        shutil.copy2(folder/'build/Release/frayxel_gpu.dll',work/(name+'.dll'))
        shutil.copy2(shader,work/(name+'.hlsl'))


if __name__=='__main__':
    build(Path(sys.argv[1]).resolve(),sys.argv[2:])
