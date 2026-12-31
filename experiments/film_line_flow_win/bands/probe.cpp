// Single-context, SDR, CPU-input research probe.
struct FxContext;
static void filmPass(FxContext&);
#include "hook.inc"

namespace {
struct Film {
    using Shader = ComPtr<ID3D11ComputeShader>;
    Shader profiles, consensus, correct;
    Texture evidence, lines, updated, lineStage;
    UINT mode = 0, w = 0, h = 0;
    static constexpr auto fmt = DXGI_FORMAT_R16G16B16A16_FLOAT;
    Film(FxContext& gpu, const wchar_t* folder) {
        auto d = gpu.device.Get();
        auto load = [&](Shader& shader, const wchar_t* name) {
            auto bytes = fxshader::readSource(std::filesystem::path(folder) / name);
            check(d->CreateComputeShader(bytes.data(), bytes.size(), nullptr, &shader), "Load Film shader");
        };
        load(profiles, L"profiles.cso");
        load(consensus, L"consensus.cso");
        load(correct, L"correct.cso");
        lines = Texture(d, 2, 9, fmt, readWrite);
        evidence = Texture(d, 73, 96, fmt, readWrite);
        lineStage = Texture(d, 2, 9, fmt, 0);
    }
};
thread_local std::unique_ptr<Film> fx;
}

extern "C" FX_API int filmMode(FxContext* gpu, const wchar_t* folder, UINT w, UINT h, UINT mode, int balanced) {
    try {
        if (!gpu || (mode && mode!=8 && mode!=16 && mode!=32 && mode!=64 && mode!=128 && mode!=256)) throw std::runtime_error("Bad probe settings");
        if (!fx) {
            if ((balanced && gpu->useHalf) || ((gpu->useHalf || balanced) && !fx11::enableCompactLuma(gpu)))
                throw std::runtime_error("Compact luma unavailable for selected tier");
            fx = std::make_unique<Film>(*gpu, folder);
        }
        if (gpu->useHalf) {
            if (std::min(w,h)<80) throw std::runtime_error("Too small for compact half luma");
            w=(w+1)/2; h=(h+1)/2;
        }
        auto& f = *fx;
        if (w != f.w || h != f.h) {
            f.updated = Texture(gpu->device.Get(), (w+3)/4, (h+3)/4, Film::fmt, readWrite);
            f.w=w; f.h=h;
        }
        f.mode = mode;
        return 0;
    } catch (const std::exception& err) { lastError=err.what(); return -1; }
}
extern "C" FX_API void filmRelease() { fx.reset(); }

static void filmPass(FxContext& gpu) {
    if (!fx || !fx->mode) return;
    auto& f = *fx;
    auto& level = gpu.frames->levels[gpu.firstLevel(true)];
    if (level.width != f.w || level.height != f.h) throw std::runtime_error("Incorrect probe size");
    Settings s{f.w, f.h, f.mode};
    auto l=level.luma.srv.Get(), v=level.flow.srv.Get();
    gpu.run(f.profiles.Get(),s,96,1,l,nullptr,0,f.evidence.uav.Get());
    gpu.run(f.consensus.Get(),s,2,f.mode==8 ? 1 : 9,nullptr,f.evidence.srv.Get(),0,f.lines.uav.Get());
    auto* line=f.lines.srv.Get();
    gpu.ctx->CSSetShaderResources(5,1,&line);
    gpu.run(f.correct.Get(),s,(f.w+31)/32,(f.h+31)/32,l,v,0,f.updated.uav.Get());
    line=nullptr;
    gpu.ctx->CSSetShaderResources(5,1,&line);
    std::swap(level.flow,f.updated);
}

// Diagnostics are pulled only after all timestamps have been collected.
extern "C" FX_API int bandRead(FxContext* gpu, uint16_t* out) {
    try {
        std::fill_n(out,72,0);
        if (!fx->mode) return 0;
        gpu->ctx->CopyResource(fx->lineStage.resource.Get(),fx->lines.resource.Get());
        Readback data(gpu->ctx.Get(), fx->lineStage.resource.Get());
        const auto* p=static_cast<const uint8_t*>(data.mapped.pData);
        for (int y=0; y<(fx->mode==8 ? 1 : 9); ++y)
            std::memcpy(out+8*y,p+y*data.mapped.RowPitch,8*sizeof(uint16_t));
        return 0;
    } catch(const std::exception& err) {lastError=err.what();return -1;}
}
