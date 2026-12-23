"""Build isolated, instrumented D3D11 standard SDR variants of v0.7.5."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
METHODS = ("base", "single", "layers", "bold")


def shader(src, method):
    if method not in METHODS[1:]+("direct",):
        raise ValueError(method)
    if method == "direct":
        src = "#define BANK_BOLD 1\n" + src
    if method in ("layers", "bold"):
        src = "#define BANK_EXTRA 1\n" + src
        if method == "bold":
            src = "#define BANK_BOLD 1\n" + src
        mark = "#ifdef FX_GUARDED_PAN\n// At most 32 votes"
        src = edit(src, mark, (HERE/"bank.hlsl").read_text(encoding="utf8")+"\n"+mark)
        line = "        nextVectors[id] = CUT_MOTION;"
        src = edit(src, line, line+"\n#ifdef FX_FINE_GRID\n        bankOut[id] = CUT_MOTION;\n#endif")
        line = "    nextVectors[id] = float4(search(p, prior.xy, false), search(p, prior.zw, true));"
        src = edit(src, line, """    float4 primary = float4(search(p, prior.xy, false), search(p, prior.zw, true));
    nextVectors[id] = primary;
#ifdef FX_FINE_GRID
    bankOut[id] = float4(minority(p, primary.xy, primary.zw, false),
                         minority(p, primary.zw, primary.xy, true));
#endif""")
    line = "float2 repairPair(inout Candidate a, inout Candidate b, float delta) {"
    src = edit(src, line, (HERE/"select.hlsl").read_text(encoding="utf8")+"\n"+line)
    line = "    rgb = lerp(rgb, raw, fallback);"
    return edit(src, line, line+"""
#ifdef FX_STANDARD_FLOW
    if (any(a.rgb != raw) || any(b.rgb != raw))
        rgb = resolveBank(id, rgb, residual, miss, difference(a.rgb,b.rgb));
#endif""")


def host(src, method):
    src = "#define FX_FLOW_READBACK 1\n" + src
    if method in ("single", "direct"):
        return src
    src = "#define FX_GATE_TEXTURE 1\n" + src
    line = "        for (UINT i = 1; i < multiplier; ++i) {\n            if (!outputs[i-1]) continue;"
    src = edit(src, line, """        auto* bank = frames->levels[first].alternative.srv.Get();
        ctx->CSSetShaderResources(5, 1, &bank);
""" + line)
    line = "        if (pixelArt && settings.passValue) {"
    src = edit(src, line, """        bank = nullptr;
        ctx->CSSetShaderResources(5, 1, &bank);
""" + line)
    # Only the offline diagnostic can request the second finest-grid texture.
    line = "        auto& grid = context->frames->levels[level];"
    start = src.index('extern "C" FX_API int fxReadFlowGrid')
    end = src.index("\n#endif", start)
    reader = src[start:end].replace("fxReadFlowGrid", "fxReadBankGrid").replace("grid.flow.", "grid.alternative.")
    if line not in reader:
        raise ValueError("Unexpected grid reader")
    return src[:end] + "\n" + reader + src[end:]


def build(work, method):
    with TemporaryDirectory(dir=work) as temp, (work/(method+".log")).open("w") as log:
        folder = Path(temp)
        prepare(ROOT, folder)
        hlsl = folder/"frayxel/midpoint.hlsl"
        cpp = folder/"native/gpu.cpp"
        for file, transform in ((hlsl, shader), (cpp, host)):
            file.write_bytes(transform(file.read_text(encoding="utf8"), method).encode())
        dest = folder/"build"
        for cmd in (["cmake", "-S", folder, "-B", dest, "-A", "x64",
                     "-DFRAYXEL_AUTO_PAN=ON", "-DBUILD_TESTING=OFF"],
                    ["cmake", "--build", dest, "--config", "Release", "--target", "frayxel_gpu"]):
            subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
        shutil.copy2(dest/"Release/frayxel_gpu.dll", work/(method+".dll"))
        shutil.copy2(hlsl, work/(method+".hlsl"))


if __name__ == "__main__":
    work, release = (Path(p).resolve() for p in sys.argv[1:3])
    if ROOT in (work, *work.parents) or work == release:
        raise ValueError("Use an external experiment folder")
    work.mkdir(exist_ok=True, parents=True)
    if (ROOT/"frayxel/midpoint.hlsl").read_text(encoding="utf8") != (release/"midpoint.hlsl").read_text(encoding="utf8"):
        raise ValueError("Reference mismatch")
    shutil.copy2(release/"frayxel_gpu.dll", work/"base.dll")
    shutil.copy2(release/"midpoint.hlsl", work/"base.hlsl")
    with ProcessPoolExecutor(3) as pool:
        jobs = [pool.submit(build, work, m) for m in METHODS[1:]+("direct",)]
        for job in jobs:
            job.result()
