// Single-context, standard SDR, CPU-input research probe.
struct FxContext;
static void filmPass(FxContext&);
#include "hook.inc"

namespace {
struct Film {
    using Shader = ComPtr<ID3D11ComputeShader>;
    Shader normal, filtered, gate, profiles, consensus, refine, lite;
    Texture gains, evidence, lines, updated, gainStage, lineStage;
    UINT mode = 0, w = 0, h = 0;
    static constexpr auto fmt = DXGI_FORMAT_R16G16B16A16_FLOAT;
    Film(FxContext& gpu, const wchar_t* folder) {
        auto d = gpu.device.Get();
        auto load = [&](Shader& shader, const wchar_t* name) {
            auto bytes = fxshader::readSource(std::filesystem::path(folder) / name);
            check(d->CreateComputeShader(bytes.data(), bytes.size(), nullptr, &shader), "Load Film shader");
        };
        normal = gpu.luminance;
        load(filtered, L"filter.cso");
        load(gate, L"gate.cso");
        load(profiles, L"profiles.cso");
        load(consensus, L"consensus.cso");
        load(refine, L"refine.cso");
        load(lite, L"lite.cso");
        gains = Texture(d, 1, 1, fmt, readWrite);
        lines = Texture(d, 2, 1, fmt, readWrite);
        evidence = Texture(d, 73, 96, fmt, readWrite);
        gainStage = Texture(d, 1, 1, fmt, 0);
        lineStage = Texture(d, 2, 1, fmt, 0);
    }
};
thread_local std::unique_ptr<Film> fx;
}

extern "C" FX_API int filmMode(FxContext* gpu, const wchar_t* folder, UINT w, UINT h, UINT mode) {
    try {
        if (!gpu || mode>8) throw std::runtime_error("Bad probe settings");
        if (!fx) fx = std::make_unique<Film>(*gpu, folder);
        auto& f = *fx;
        if (w != f.w || h != f.h) {
            f.updated = Texture(gpu->device.Get(), (w+3)/4, (h+3)/4, Film::fmt, readWrite);
            f.w=w; f.h=h;
        }
        f.mode = mode;
        gpu->luminance = (mode & 1) ? f.filtered : f.normal;
        return 0;
    } catch (const std::exception& err) { lastError=err.what(); return -1; }
}
extern "C" FX_API void filmRelease() { fx.reset(); }

static void filmPass(FxContext& gpu) {
    if (!fx || !(fx->mode & 14)) return;
    auto& f = *fx;
    auto& level = gpu.frames->levels.front();
    if (level.width != f.w || level.height != f.h) throw std::runtime_error("Incorrect probe size");
    Settings s{f.w, f.h, f.mode};
    auto l=level.luma.srv.Get(), v=level.flow.srv.Get();
    if (f.mode & 4)
        gpu.run(f.gate.Get(),s,1,1,nullptr,v,0,f.gains.uav.Get());
    if (f.mode & 10) {
        gpu.run(f.profiles.Get(),s,96,1,l,nullptr,0,f.evidence.uav.Get());
        gpu.run(f.consensus.Get(),s,2,1,nullptr,f.evidence.srv.Get(),0,f.lines.uav.Get());
    }
    ID3D11ShaderResourceView* line = (f.mode&10) ? f.lines.srv.Get() : nullptr;
    gpu.ctx->CSSetShaderResources(5,1,&line);
    gpu.run(f.mode==8 ? f.lite.Get() : f.refine.Get(),s,(f.w+31)/32,(f.h+31)/32,l,v,0,f.updated.uav.Get(),
            (f.mode&4) ? f.gains.srv.Get() : nullptr);
    line=nullptr;
    gpu.ctx->CSSetShaderResources(5,1,&line);
    std::swap(level.flow,f.updated);
}

// Diagnostics are pulled only after all timestamps have been collected.
extern "C" FX_API int filmRead(FxContext* gpu, uint16_t* out) {
    try {
        std::fill_n(out,12,0);
        auto read = [&](Texture& dst, Texture& src, int offset, int n) {
            gpu->ctx->CopyResource(dst.resource.Get(),src.resource.Get());
            Readback data(gpu->ctx.Get(), dst.resource.Get());
            std::memcpy(out+offset, data.mapped.pData, n*sizeof(uint16_t));
        };
        if(fx->mode&4) read(fx->gainStage, fx->gains, 0,4);
        if(fx->mode&10) read(fx->lineStage, fx->lines, 4,8);
        return 0;
    } catch(const std::exception& err) {lastError=err.what();return -1;}
}
