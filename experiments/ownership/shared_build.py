"""One last isolated comparison. 31 = support 31, 32 = same search with history veto."""
import argparse
from pathlib import Path

from experiments.direction.build import build, specialize
from experiments.flow12.build import edit
from experiments.ownership.build import source


def shared(text, shader):
    text = specialize(text, shader)
    text = edit(text, "Texture spare;", """Texture spare, prior;
    bool validPrior = false;""")
    text = edit(text, "if (!s || level > 3 || mode > 3) return -1;", """
    if (!s || level != 3 || (mode != 1 && mode != 2)) return -1;
    if (s->frames) s->frames->validPrior = false;""")
    text = edit(text, "UINT(correctionLevel), correctionMode, {}};", """UINT(correctionLevel), 1u, {}};
                if (correctionMode == 2 && !frames->prior.resource)
                    frames->prior = Texture(device.Get(), (it->width+3)/4, (it->height+3)/4,
                                            DXGI_FORMAT_R16G16B16A16_FLOAT, D3D11_BIND_SHADER_RESOURCE);
                params.weights[0] = frames->validPrior ? 1.f : 0.f;""")
    text = edit(text, "frames->spare.uav.Get());",
                "frames->spare.uav.Get(), frames->validPrior ? frames->prior.srv.Get() : nullptr);")
    marker = "std::swap(it->flow, frames->spare);"
    return edit(text, marker, marker + """
                if (correctionMode == 2) {
                    ctx->CopyResource(frames->prior.resource.Get(), it->flow.resource.Get());
                    frames->validPrior = true;
                }""")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("release", type=Path)
    args = p.parse_args()
    root = Path(__file__).resolve().parents[2]
    folder = args.folder.resolve()
    if root in (folder, *folder.parents):
        raise ValueError("Use an external scratch directory")
    if ((args.release / "midpoint.hlsl").read_text(encoding="utf8") !=
            (root / "frayxel/midpoint.hlsl").read_text(encoding="utf8")):
        raise ValueError("Rebuild the shader bundle and flow probe from this checkout")
    build(folder, args.release.resolve(), "#define SHARED_FRAME 1\n" + source("support"), shared)
