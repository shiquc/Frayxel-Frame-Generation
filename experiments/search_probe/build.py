"""Build two separate D3D11 experiments from a temporary copy of the SDK."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def color(shader):
    code = (HERE / "color.hlsl").read_text(encoding="utf8")
    anchor = "float2 patchCosts(float2 center, float2 delta, float spacing) {"
    shader = edit(shader, anchor, code + "\n" + anchor)
    anchor = "    float2 grid = (p + 0.5) / 8;"
    shader = edit(shader, anchor, anchor + """
    float2 localBest = best;
    float localCost = cost, parentCost = 1e6;
    float2 parentBest = 0;""")
    anchor = "        float trial = patchCost(p, d, reverse, spacing) + 0.01 * min(length(d - prior), 4);"
    shader = edit(shader, anchor, anchor + """
        if (trial < parentCost) { parentCost = trial; parentBest = d; }""")
    anchor = "#else\n#ifdef FX_SPARSE_GRID\n    const int radius = 1;"
    return edit(shader, anchor, """
#if !defined(FX_PERFORMANCE)
    [branch] if (abs(localCost - parentCost) <= 0.08 && length(localBest - parentBest) >= 2) {
        float2 alt = parentCost < localCost ? localBest : parentBest;
        float2 spot = p + 0.5;
        if (all(spot + alt >= 0.5) && all(spot + alt <= size - 0.5) &&
            all(spot + best >= 0.5) && all(spot + best <= size - 0.5)) {
            float2 ref = probeChroma(spot, reverse);
            float oldErr = length(ref - probeChroma(spot + best, !reverse));
            float newErr = length(ref - probeChroma(spot + alt, !reverse));
            if (newErr + 0.06 < oldErr) best = alt;
        }
    }
#endif
""" + anchor)


def axis(shader):
    code = (HERE / "axis.hlsl").read_text(encoding="utf8")
    anchor = "float4 pairedCoarse(float2 p, out float4 local) {"
    shader = edit(shader, anchor, code + "\n" + anchor)
    anchor = "                    float2 d = float2(step * side, row);"
    shader = edit(shader, anchor, anchor + """
#ifdef FX_GUARDED_PAN
                    d = probeOffset(probeAxis, step * side, row);
#endif""")
    anchor = "    if (lane == 0) directionVotes = 0;"
    shader = edit(shader, anchor, anchor + "\n    pickAxis(id, lane);")
    return edit(shader, "        a = panVote(trial.x);\n        b = panVote(-trial.z);",
                """        a = panVote(probeAxis == 1 ? trial.y : trial.x);
        b = panVote(probeAxis == 1 ? -trial.w : -trial.z);""")


def guarded(shader):
    # In the guarded wide kernel only, retry if the horizontal vote failed.
    shader = axis(shader)
    shader = edit(shader, "groupshared uint directionVotes;", "groupshared uint directionVotes, retryVotes;")
    shader = edit(shader, "groupshared uint probeAxis;", "groupshared uint probeAxis;\nstatic uint chosenAxis;")
    shader = edit(shader, "d = probeOffset(probeAxis,", "d = probeOffset(chosenAxis,")
    shader = edit(shader, "    pickAxis(id, lane);", """    if (lane == 0) retryVotes = 0;
    chosenAxis = 0;
    pickAxis(id, lane);""")
    shader = edit(shader, "        a = panVote(probeAxis == 1 ? trial.y : trial.x);",
                  "        a = panVote(trial.x);")
    shader = edit(shader, "        b = panVote(probeAxis == 1 ? -trial.w : -trial.z);",
                  "        b = panVote(-trial.z);")
    shader = edit(shader, "    if (!valid) return;\n    uint plus = directionVotes",
                  "    uint plus = directionVotes")
    anchor = "    if (a != winner) trial.xy = local.xy;"
    return edit(shader, anchor, """    bool retry = !winner && probeAxis != 0;
    if (retry && valid && !cut) {
        chosenAxis = probeAxis;
        float2 p = min(id * 4.0 + 1.5, float2(size) - 1);
        trial = pairedCoarse(p, local);
        a = panVote(probeAxis == 1 ? trial.y : trial.x);
        b = panVote(probeAxis == 1 ? -trial.w : -trial.z);
        if (a + b != 0) InterlockedAdd(retryVotes, a + b);
    }
    GroupMemoryBarrierWithGroupSync();
    if (!valid) return;
    if (retry) {
        plus = retryVotes & 255u;
        minus = retryVotes >> 8;
        winner = plus > minus ? 1u : 256u;
        if (plus == minus || max(plus, minus) < FX_PAN_SUPPORT) winner = 0;
    }
""" + anchor)


def build(work, release, name):
    if ROOT in (work, *work.parents):
        raise ValueError("Use an external scratch directory")
    work.mkdir(parents=True, exist_ok=True)
    original = (ROOT / "frayxel/midpoint.hlsl").read_text(encoding="utf8")
    if (release / "midpoint.hlsl").read_text(encoding="utf8") != original:
        raise ValueError("Reference shader mismatch")
    if name == "base":
        shutil.copy2(release / "frayxel_gpu.dll", work / "base.dll")
        shutil.copy2(release / "midpoint.hlsl", work / "base.hlsl")
        return
    with TemporaryDirectory(dir=work) as tmp:
        src = Path(tmp)
        prepare(ROOT, src)
        shader = src / "frayxel/midpoint.hlsl"
        shader.write_bytes({"color": color, "axis": axis, "guard": guarded}[name](original).encode())
        if name == "color":
            gpu = src / "native/gpu.cpp"
            anchor = "        if (detectCut) ctx->CSSetShaderResources(0, 1, images);"
            text = edit(gpu.read_text(encoding="utf8"), "        ID3D11ShaderResourceView* coarse = nullptr;",
                        "        ctx->CSSetShaderResources(5, 1, &a);\n        ID3D11ShaderResourceView* coarse = nullptr;")
            gpu.write_bytes(edit(text, anchor, """        ID3D11ShaderResourceView* unused = nullptr;
        ctx->CSSetShaderResources(5, 1, &unused);
""" + anchor).encode())
        dest = src / "build"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64", "-DFRAYXEL_AUTO_PAN=ON",
                        "-DBUILD_TESTING=OFF"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target", "frayxel_gpu"], check=True)
        shutil.copy2(dest / "Release/frayxel_gpu.dll", work / (name + ".dll"))
        shutil.copy2(shader, work / (name + ".hlsl"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("release", type=Path)
    p.add_argument("names", nargs="+", choices=["base", "color", "axis", "guard"])
    args = p.parse_args()
    for name in args.names:
        build(args.work.resolve(), args.release.resolve(), name)
