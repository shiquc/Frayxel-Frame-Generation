"""Build embedded D3D11 variants in a new external directory."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import sys

from experiments.coverage.build import prepare
from experiments.flow12.build import edit

ROOT = Path(__file__).resolve().parents[2]
TRIALS = ("min16", "int8q", "fp8q", "fp32")
METHODS = ("base", "u8", "mixed", *TRIALS, "u8min16")


def shader(src, method):
    if method == "fp32":
        return src
    if method == "fp8q":
        # Positive E4M3, bias 7. Step 2^-9 for subnormals. SDR only.
        anchor = "[numthreads(8,8,1)]\nvoid luminance"
        src = edit(src, anchor, """float2 quant8(float2 x) {
    float2 stepSize = asfloat(max(asuint(x) & 0x7f800000u, 0x3c800000u)) * 0.125;
    return round(x / stepSize) * stepSize;
}

""" + anchor)
        for v in ("float2(dot(imageA[p].rgb, coeff), dot(imageB[p].rgb, coeff))",
                  "luma.SampleLevel(linearClamp, (2.0 * p + 1) / float2(w,h), 0)"):
            src = edit(src, "nextLuma[p] = "+v+";", "nextLuma[p] = quant8("+v+");")
        return src
    block = src[src.index("float2 patchCosts("):src.index("// A single-direction search")]
    if method == "min16":
        body = block
        for name in ("cost", "a", "b"):
            body = edit(body, "float2 "+name+" =", "min16float2 "+name+" =")
        body = edit(body, "cost *= 25.0 / 13.0;", "return float2(cost) * (25.0 / 13.0);")
    elif method == "int8q":
        body = edit(block, "float2 cost = 0;", "int2 total = 0;")
        body = edit(body, "cost += abs(a - b.yx);", """int2 qa = (int2)round(saturate(a) * 255.0) - 128;
            int2 qb = (int2)round(saturate(b) * 255.0) - 128;
            total += abs(qa - qb.yx);""")
        body = edit(body, "    }\n#ifndef FX_FINE_GRID\n    // Keep",
                    "    }\n    float2 cost = float2(total) / 255.0;\n#ifndef FX_FINE_GRID\n    // Keep")
    else:
        raise ValueError(method)
    return edit(src, block, body)


def build(work, method):
    src = work/method
    src.mkdir()
    prepare(ROOT, src)
    path = src/"frayxel/midpoint.hlsl"
    path.write_bytes(shader(path.read_text(encoding="utf8"), method).encode())
    if method == "fp32":
        cpp = src/"native/gpu.cpp"
        code = edit(cpp.read_text(encoding="utf8"), "DXGI_FORMAT_R8G8_UNORM : DXGI_FORMAT_R16G16_FLOAT;",
                    "DXGI_FORMAT_R8G8_UNORM : DXGI_FORMAT_R32G32_FLOAT;")
        cpp.write_bytes((code + """
extern "C" __declspec(dllexport) int precisionSupport(FxContext* ctx) {
    D3D11_FEATURE_DATA_SHADER_MIN_PRECISION_SUPPORT s{};
    if (FAILED(ctx->device->CheckFeatureSupport(D3D11_FEATURE_SHADER_MIN_PRECISION_SUPPORT,
                                                &s, sizeof(s)))) return -1;
    return !!(s.AllOtherShaderStagesMinPrecision & D3D11_SHADER_MIN_PRECISION_16_BIT);
}
""").encode())
    dest = src/"build"
    with (work/(method+".log")).open("wb") as log:
        for args in (["-S", src, "-B", dest, "-A", "x64", "-DBUILD_TESTING=OFF"],
                     ["--build", dest, "--config", "Release", "--target", "frayxel_gpu"]):
            subprocess.run(["cmake", *args], stdout=log, stderr=subprocess.STDOUT, check=True)
    shutil.copy2(dest/"Release/frayxel_gpu.dll", work/(method+".dll"))
    shutil.copy2(path, work/(method+".hlsl"))


if __name__ == "__main__":
    work, release = (Path(s).resolve() for s in sys.argv[1:3])
    if ROOT in (work, *work.parents) or work == release:
        raise ValueError("Use a separate external build directory")
    if (release/"midpoint.hlsl").read_text(encoding="utf8") != (ROOT/"frayxel/midpoint.hlsl").read_text(encoding="utf8"):
        raise ValueError("Check reference build")
    work.mkdir(parents=True, exist_ok=True)
    for name in ("base", "u8", "mixed"):
        shutil.copy2(release/"frayxel_gpu.dll", work/(name+".dll"))
        shutil.copy2(release/"midpoint.hlsl", work/(name+".hlsl"))
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda m: build(work, m), sys.argv[3:] or TRIALS))
    for suffix in (".dll", ".hlsl"):
        shutil.copy2(work/("min16"+suffix), work/("u8min16"+suffix))
