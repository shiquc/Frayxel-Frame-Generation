"""Offline ablations and reciprocal horizontal candidates for the first flow grid."""
from experiments.pan_luma.build import ROOT, edit


def shader(m):
    if m in ("fused","nearest","trunc","float"):
        src=(ROOT/"experiments/pan_luma/fused.hlsl").read_text(encoding="utf8")
        if m!="fused":
            # For normalized RGBA8 input every nonzero luminance is normal in FP16.
            precision={"nearest":"asfloat((asuint(v) + 4095u + ((asuint(v)>>13)&1u)) & 0xffffe000u)",
                       "trunc":"asfloat(asuint(v) & 0xffffe000u)", "float":"v"}
            src=edit(src,"f16tof32(f32tof16(v))",precision[m])
        return src,[0]
    src = (ROOT/"frayxel/midpoint.hlsl").read_text(encoding="utf8")
    if m=="split":
        src = "RWTexture2D<float2> nextPrecise : register(u4);\n"+src
        for expr in ("float2(dot(imageA[p].rgb, coeff), dot(imageB[p].rgb, coeff))",
                     "luma.SampleLevel(linearClamp, (2.0 * p + 1) / float2(w,h), 0)"):
            src = edit(src,"nextLuma[p] = "+expr+";",
                       "float2 value = "+expr+";\n    nextLuma[p] = value;\n    nextPrecise[p] = value;")
        return src,[0,1]
    anchor = "    nextVectors[id] = cut ? CUT_MOTION.xxxx : trial;"
    if m in ("cost8","cost16"):
        code = """    float2 pos = min(id*4.0+1.5, float2(size)-1);
    float c = patchCost(pos,float2(3,0),true,1.5)+0.009;
    float d = patchCost(pos,float2(-2,0),true,1.5)+0.006;
    trial = float4(c,d,(c-d)*100,patchCost(pos,0,true,1.5));
"""
    elif m in ("force","break16"):
        # Counterfactual for one known synthetic case only, never score as a candidate.
        code = "    if (all(id == uint2(3,1))) trial.z = "+("3.0" if m=="force" else "-2.0")+";\n"
    elif m in ("detail","verify","strict","traceA","traceB"):
        start = "    refineCoarse(p, false, spacing, strength, inner.xy, innerCost.x, staticCost.x, best.xy, cost.x);"
        stop = "    refineCoarse(p, true, spacing, strength, inner.zw, innerCost.y, staticCost.y, best.zw, cost.y);"
        if m in ("traceA","traceB"):
            return edit(src,start,"    return float4(best.zw,inner.zw);\n"+start),[13]
        header = (ROOT/"experiments/pan_luma/verify.hlsl").read_text(encoding="utf8")
        marker = "float4 pairedCoarse(float2 p, out float4 local) {"
        src = edit(src,marker,header+"\n"+marker)
        src = edit(src,start,"    float4 raw = best;\n    float2 originalCost = cost;\n"+start)
        check = """
    bool strongPair = all(raw.xy == -raw.zw) && abs(raw.x) >= 3 && abs(raw.y) <= 1;
    [branch] if (strongPair && max(originalCost.x,originalCost.y) < 0.5) {
        [branch] if (length(raw.xy-best.xy) >= 3 && keepLong(p,raw.xy,best.xy,false)) {
            best.xy = raw.xy;
            cost.x = originalCost.x;
        }
        [branch] if (length(raw.zw-best.zw) >= 3 && keepLong(p,raw.zw,best.zw,true)) {
            best.zw = raw.zw;
            cost.y = originalCost.y;
        }
    }
"""
        if m=="detail":
            check=check.replace("strongPair && max(originalCost.x,originalCost.y) < 0.5","strongPair")
        if m=="strict":
            src=edit(src,"a + 0.01 < b * 0.8","a + 0.02 < b * 0.6")
        return edit(src,stop,stop+check),[113]
    elif m in ("pair","guard","axis","trace8","trace16"):
        start = "    refineCoarse(p, false, spacing, strength, inner.xy, innerCost.x, staticCost.x, best.xy, cost.x);"
        stop = "    refineCoarse(p, true, spacing, strength, inner.zw, innerCost.y, staticCost.y, best.zw, cost.y);"
        if m.startswith("trace"):
            code = """
    float orig = innerCost.y;
    float2 delta = inner.zw;
    float refined = orig;
    refineHalf(p,true,spacing,strength,delta,refined);
    return float4(best.z,inner.z,delta.x,(refined-cost.y-0.08*(length(best.zw)-length(delta)))*1000);
"""
            return edit(src,start,code+start),[13]
        gate = {
            "pair":"all(best.xy == -best.zw) && abs(best.x) >= 3 && abs(best.y) <= 1",
            "guard":"all(best.xy == -best.zw) && abs(best.x) >= 3 && abs(best.y) <= 1 && max(cost.x,cost.y) < 0.5",
            "axis":"abs(best.x) >= 3 && abs(best.y) <= 1 && abs(best.z) >= 3 && abs(best.w) <= 1 && best.x*best.z < 0"
        }[m]
        code = "    bool reciprocal = "+gate+";\n    if (reciprocal) inner = 0;\n"
        return edit(src,start,code+start),[13]
    elif m=="noinner":
        return edit(src,"if (staticCost >= 1 &&","if (false && staticCost >= 1 &&"),[13]
    else:
        # A motion and its reverse cannot both point across the same translating surface.
        # Never replace using a match from outside the local search radius.
        code = """
    float2 center = min(id*4.0+1.5, float2(size)-1);
    float2 v = trial.xy, w = trial.zw;
    if (v.x*w.x > 0 && max(abs(v.x),abs(w.x)) >= 2 &&
        max(abs(v.x),abs(w.x)) <= 4 && max(abs(v.y),abs(w.y)) <= 1) {
        float2 oldCost = float2(patchCost(center,v,false,1.5),patchCost(center,w,true,1.5));
        float2 altCost = float2(patchCost(center,-w,false,1.5),patchCost(center,-v,true,1.5));
        float2 other = float2(patchCost(center,v,false,2.35),patchCost(center,w,true,2.35));
        float2 crossCost = float2(patchCost(center,-w,false,2.35),patchCost(center,-v,true,2.35));
        float2 gain = (oldCost-altCost)+(other-crossCost);
        if (abs(v.x) < abs(w.x) && altCost.x < oldCost.x+0.12 && gain.x > 0.0)
            trial.xy = -w;
        if (abs(w.x) < abs(v.x) && altCost.y < oldCost.y+0.12 && gain.y > 0.0)
            trial.zw = -v;
    }
"""
        if m=="dual": pass
        elif m=="tie":
            code = code.replace("0.12","0.035").replace(" && gain.x > 0.0","").replace(" && gain.y > 0.0","")
        elif m=="recip":
            code = code.replace("abs(v.x) < abs(w.x)","gain.x > gain.y").replace("abs(w.x) < abs(v.x)","gain.y > gain.x")
        else: raise ValueError(m)
    return edit(src,anchor,code+anchor),[13]
