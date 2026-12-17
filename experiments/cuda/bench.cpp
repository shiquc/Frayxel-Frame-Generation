// Offline benchmark only. Reuse the exact D3D11 I/O and timestamp machinery.
#include "gpu.cpp"
#include "launch.h"
#include <cuda_d3d11_interop.h>

namespace {
void require(cudaError_t s) {
    if (s != cudaSuccess)
        throw std::runtime_error(cudaGetErrorString(s));
}

struct Views {
    cudaTextureObject_t tex = 0;
    cudaSurfaceObject_t surf = 0;
    void init(cudaArray_t arr, bool read, bool write, bool color) {
        cudaResourceDesc resource{};
        resource.resType = cudaResourceTypeArray;
        resource.res.array.array = arr;
        if (read) {
            cudaTextureDesc d{};
            d.filterMode = cudaFilterModeLinear;
            d.addressMode[0] = d.addressMode[1] = cudaAddressModeClamp;
            d.readMode = color ? cudaReadModeNormalizedFloat : cudaReadModeElementType;
            require(cudaCreateTextureObject(&tex, &resource, &d, nullptr));
        }
        if (write)
            require(cudaCreateSurfaceObject(&surf, &resource));
    }
    ~Views() {
        if (surf)
            cudaDestroySurfaceObject(surf);
        if (tex)
            cudaDestroyTextureObject(tex);
    }
};
struct Field {
    cudaArray_t array = nullptr;
    std::unique_ptr<Views> view;
    void create(int w, int h, int n) {
        cudaChannelFormatDesc fmt = {16, 16, n == 4 ? 16 : 0, n == 4 ? 16 : 0, cudaChannelFormatKindFloat};
        require(cudaMallocArray(&array, &fmt, w, h, cudaArraySurfaceLoadStore));
        view = std::make_unique<Views>();
        view->init(array, true, true, false);
    }
    ~Field() {
        view.reset();
        if (array)
            cudaFreeArray(array);
    }
};
struct Pipeline {
    Layer levels[6]{};
    Field light[6], motion[6];
    int count = 0;
    cudaEvent_t events[4]{};
    cudaGraphicsResource_t io[3]{};
    void init(Transfers &images, int w, int h) {
        for (auto &event : events)
            require(cudaEventCreate(&event));
        ID3D11Resource *p[] = {images.a.resource.Get(), images.b.resource.Get(),
                               images.output.resource.Get()};
        for (int k = 0; k < 3; k++) {
            require(cudaGraphicsD3D11RegisterResource(
                &io[k], p[k], k == 2 ? cudaGraphicsRegisterFlagsSurfaceLoadStore : 0));
        }
        for (int i = 0; i < 6; i++) {
            light[i].create(w, h, 2);
            motion[i].create((w + 3) / 4, (h + 3) / 4, 4);
            auto &a = *light[i].view;
            auto &b = *motion[i].view;
            levels[i] = {w, h, a.tex, b.tex, a.surf, b.surf};
            ++count;
            if (std::min(w, h) < 40)
                break;
            w = (w + 1) / 2;
            h = (h + 1) / 2;
        }
    }
    ~Pipeline() {
        for (auto r : io)
            if (r)
                cudaGraphicsUnregisterResource(r);
        for (auto e : events)
            if (e)
                cudaEventDestroy(e);
    }
};
struct Mapping {
    Pipeline &p;
    bool mapped = false;
    Views views[3];
    void open() {
        require(cudaGraphicsMapResources(3, p.io));
        mapped = true;
        for (int i = 0; i < 3; i++) {
            cudaArray_t arr{};
            require(cudaGraphicsSubResourceGetMappedArray(&arr, p.io[i], 0, 0));
            views[i].init(arr, i < 2, i == 2, true);
        }
    }
    void close() {
        require(cudaGraphicsUnmapResources(3, p.io));
        mapped = false;
    }
    ~Mapping() {
        if (mapped)
            cudaGraphicsUnmapResources(3, p.io);
    }
};

// This standalone DLL only accepts synchronous CPU RGBA8 test frames.
// Register once per size and keep CUDA arrays private to this context.
struct Experiment {
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> ctx;
    ComPtr<ID3D11Query> disjoint, start, finish;
    std::unique_ptr<Transfers> images;
    std::unique_ptr<Pipeline> pipeline;
    int ordinal = -1;
    explicit Experiment(int adapter) {
        std::wstring name;
        auto selected = selectAdapter(adapter, name);
        require(cudaD3D11GetDevice(&ordinal, selected.Get()));
        require(cudaSetDevice(ordinal));
        check(D3D11CreateDevice(selected.Get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr, 0, nullptr, 0,
                                D3D11_SDK_VERSION, &device, nullptr, &ctx),
              "Device");
        D3D11_QUERY_DESC q{D3D11_QUERY_TIMESTAMP_DISJOINT, 0};
        check(device->CreateQuery(&q, &disjoint), "Clock");
        q.Query = D3D11_QUERY_TIMESTAMP;
        check(device->CreateQuery(&q, &start), "Start");
        check(device->CreateQuery(&q, &finish), "Finish");
    }
    void run(int w, int h, const uint8_t *a, const uint8_t *b, const float *weights, uint8_t *dst,
             double *times) {
        if (!a || !b || !dst || !times || std::min(w, h) < 32 || std::max(w, h) > 16384)
            throw std::invalid_argument("Invalid CUDA image arguments");
        require(cudaSetDevice(ordinal));
        Model model{};
        if (weights) {
            for (int i = 0; i < 121; ++i) {
                if (!std::isfinite(weights[i]))
                    throw std::invalid_argument("Invalid weight");
                model.w[i] = weights[i];
            }
        }
        if (!pipeline || w != pipeline->levels[0].w || h != pipeline->levels[0].h) {
            pipeline.reset();
            images = std::make_unique<Transfers>(device.Get(), w, h);
            auto next = std::make_unique<Pipeline>();
            next->init(*images, w, h);
            pipeline = std::move(next);
        }
        auto &p = *pipeline;
        ctx->UpdateSubresource(images->a.resource.Get(), 0, nullptr, a, w * 4, 0);
        ctx->UpdateSubresource(images->b.resource.Get(), 0, nullptr, b, w * 4, 0);
        ctx->Begin(disjoint.Get());
        ctx->End(start.Get());
        // The blocking D3D readback completes before mapped view handles are destroyed.
        Mapping map{p};
        map.open();
        launch(p.levels, p.count, map.views[0].tex, map.views[1].tex, map.views[2].surf, model,
               weights != nullptr, p.events);
        require(cudaGetLastError());
        map.close();
        ctx->End(finish.Get());
        ctx->End(disjoint.Get());
        Readback data(ctx.Get(), images->staging.resource.Get(), images->output.resource.Get());
        for (int y = 0; y < h; y++)
            std::memcpy(dst + size_t(y) * w * 4,
                        static_cast<uint8_t *>(data.mapped.pData) + size_t(y) * data.mapped.RowPitch, w * 4);
        D3D11_QUERY_DATA_TIMESTAMP_DISJOINT clock{};
        UINT64 begin = 0, end = 0;
        if (ctx->GetData(disjoint.Get(), &clock, sizeof(clock), 0) != S_OK || clock.Disjoint ||
            !clock.Frequency || ctx->GetData(start.Get(), &begin, sizeof(begin), 0) != S_OK ||
            ctx->GetData(finish.Get(), &end, sizeof(end), 0) != S_OK || end <= begin)
            throw std::runtime_error("Invalid GPU timestamps");
        for (int i = 0; i < 3; i++) {
            float ms = 0;
            require(cudaEventElapsedTime(&ms, p.events[i], p.events[i + 1]));
            times[i] = ms;
        }
        times[3] = 1000. * (end - begin) / clock.Frequency;
    }
};
} // namespace
extern "C" __declspec(dllexport) Experiment *create37(int adapter) {
    try {
        return new Experiment(adapter);
    } catch (const std::exception &e) {
        lastError = e.what();
        return nullptr;
    }
}
extern "C" __declspec(dllexport) void destroy37(Experiment *p) { delete p; }
extern "C" __declspec(dllexport) int run37(Experiment *p, int w, int h, const uint8_t *a, const uint8_t *b,
                                           const float *weights, uint8_t *dst, double *times) {
    try {
        if (!p)
            throw std::invalid_argument("Missing CUDA context");
        p->run(w, h, a, b, weights, dst, times);
        return 0;
    } catch (cudaError_t e) {
        lastError = cudaGetErrorString(e);
        return -1;
    } catch (const std::exception &e) {
        lastError = e.what();
        return -1;
    }
}
