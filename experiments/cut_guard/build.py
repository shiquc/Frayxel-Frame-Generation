"""Build the isolated SDR correlation veto against the same 075 reference."""
from pathlib import Path
import sys

from experiments.trajectory import build as builder
from experiments.flow12.build import edit


def candidate(src):
    src = edit(src, "groupshared int cutBins[16];", """groupshared int cutBins[16];
groupshared float2 sums[256];
groupshared float3 products[256];""")
    src = edit(src, "cutStats[lane] = float4(a - b, delta);", """cutStats[lane] = float4(a - b, delta);
    sums[lane] = light;
    products[lane] = float3(light * light, light.x * light.y);""")
    src = edit(src, "cutStats[lane] += cutStats[lane + stride];", """cutStats[lane] += cutStats[lane + stride];
            sums[lane] += sums[lane + stride];
            products[lane] += products[lane + stride];""")
    return edit(src, "bool cut = (avg.w > 0.115", """float2 m = sums[0] / 256;
        float3 v = products[0] / 256 - float3(m * m, m.x * m.y);
        bool similar = min(v.x, v.y) > 0.0016 && v.z > 0.60 * sqrt(max(0, v.x * v.y));
        bool cut = (!similar && avg.w > 0.115""")


if __name__ == "__main__":
    builder.candidate = candidate
    builder.build(*(Path(p).resolve() for p in sys.argv[1:]))
