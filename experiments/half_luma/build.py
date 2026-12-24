"""Isolated D3D11 performance profile probe. No edits to SDK sources."""
from pathlib import Path
import subprocess
import sys

from experiments.flow12.build import edit

ROOT = Path(__file__).resolve().parents[2]


def build(work, release):
    if ROOT in (work, *work.parents):
        raise ValueError("Build outside the repository")
    work.mkdir(parents=True)
    native = ROOT/"native"
    shader = (ROOT/"frayxel/balanced.hlsl").read_text(encoding="utf8")
    shader = edit(shader, "uint2 size;", "uint2 size; uint2 original;")
    shader = edit(shader, "Texture2D<float4> imageA", """SamplerState linearClamp : register(s0);
Texture2D<float4> imageA""")
    shader = edit(shader, "float2 v = float2(dot(imageA[at].rgb, coeff), dot(imageB[at].rgb, coeff));",
                  """float2 uv = (2.0 * at + 1) / float2(original);
        float2 v = float2(dot(imageA.SampleLevel(linearClamp, uv, 0).rgb, coeff),
                          dot(imageB.SampleLevel(linearClamp, uv, 0).rgb, coeff));""")
    src = (native/"gpu.cpp").read_text(encoding="utf8")
    src = edit(src, "mode != FX_LUMA_MIXED))", "mode != FX_LUMA_MIXED && mode != 3))")
    src = edit(src, "context->lumaMode = mode;", '''if (mode == 3) {
            if (context->color || context->frames) throw std::invalid_argument("Fresh SDR stream only");
            auto code = fxshader::compile(R"FX(''' + shader + ''')FX", fxshader::Luma, true);
            check(context->device->CreateComputeShader(code->GetBufferPointer(), code->GetBufferSize(),
                  nullptr, &context->balancedLuma), "Probe");
        }
        context->lumaMode = mode;''')
    src = edit(src, "if (balanced && std::min(w, h) >= 40)", """if (mode == 3) {
            if (!half || std::min(w,h) < 79) throw std::invalid_argument("Expected two half-flow levels");
            halfSource = Texture(d, (w+3)/4, (h+3)/4, DXGI_FORMAT_R16G16_FLOAT, readWrite);
        } else if (balanced && std::min(w, h) >= 40)""")
    src = edit(src, "halfSource.resource && levels.size() < 2",
               "halfSource.resource && levels.size() < (mode == 3 ? 3 : 2)")
    src = edit(src, "const auto& mid = frames->levels[1];", """const size_t offset = lumaMode == 3;
        const auto& fine = frames->levels[offset];
        const auto& mid = frames->levels[offset + 1];""")
    src = edit(src, "balancedLuma.Get(), {full.width, full.height}",
               "balancedLuma.Get(), {fine.width, fine.height, full.width, full.height}")
    src = edit(src, "nullptr, nullptr, 0, full.luma.uav.Get()", "nullptr, nullptr, 0, fine.luma.uav.Get()")
    src = edit(src, "start = 2;", "start = first + 2;")
    (work/"gpu.cpp").write_text(src, encoding="utf8")
    rt = (native/"realtime_d3d11.cpp").read_text(encoding="utf8")
    (work/"rt.cpp").write_text(edit(rt, "c->lumaMode > FX_LUMA_MIXED", "c->lumaMode > 3"), encoding="utf8")
    bench = (ROOT/"tests/realtime_bench.cpp").read_text(encoding="utf8")
    bench = edit(bench, "config.shaderVariant = variant;", """config.shaderVariant = variant ? FXRT_PERFORMANCE : FXRT_STANDARD;
        config.lumaMode = variant ? variant - 1 : 0;""")
    bench = edit(bench, "{FXRT_STANDARD, FXRT_BALANCED, FXRT_PERFORMANCE}", "{0u,1u,2u,3u,4u}")
    bench = edit(bench, "add(variant, variant == FXRT_PERFORMANCE, false);",
                 "add(variant, variant != 0, false);")
    (work/"bench.cpp").write_text(bench, encoding="utf8")
    (work/"CMakeLists.txt").write_text(f"""cmake_minimum_required(VERSION 3.20)
project(half_luma LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 17)
add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN FX_AUTO_PAN)
include_directories("{native.as_posix()}" "{release.as_posix()}" "{ROOT.as_posix()}/tests")
add_library(probe SHARED gpu.cpp rt.cpp)
target_compile_definitions(probe PRIVATE FX_EMBED_SHADERS FRAYXEL_BUILD)
target_link_libraries(probe PRIVATE d3d11 dxgi d3dcompiler)
add_executable(bench bench.cpp)
target_link_libraries(bench PRIVATE probe d3d11 dxgi)
""", encoding="utf8")
    subprocess.run(["cmake", "-S", work, "-B", work/"build", "-A", "x64"], check=True)
    subprocess.run(["cmake", "--build", work/"build", "--config", "Release"], check=True)


if __name__ == "__main__":
    build(*(Path(x).resolve() for x in sys.argv[1:]))
