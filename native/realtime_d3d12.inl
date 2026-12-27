// Shares the dual-frame pipeline cache, descriptor writer and scratch allocator.
namespace {
struct Native12 {
    using Input = FxRtInput12;
    using Producer = Slot12;
    struct Snapshot : rt::History {
        Resource texture;
        ID3D12Resource *handle() const { return texture.Get(); }
    };
    struct Slot {
        ComPtr<ID3D12Fence> fence;
        UINT64 value = 0;
        ComPtr<ID3D12QueryHeap> timer;
        Resource readback;
    };
    FxD3D12 fx;
    D3D12_COMMAND_LIST_TYPE type;
    UINT64 frequency = 0;
    std::array<Slot, FXRT_SLOT_COUNT> jobs;

    Native12(ID3D12Device *d, ID3D12CommandQueue *q) : fx(d, FX_MAX_FLOW_MULTIPLIER, nullptr), type(q->GetDesc().Type) {}
    void timers(ID3D12CommandQueue *q) {
        check(q->GetTimestampFrequency(&frequency));
        D3D12_QUERY_HEAP_DESC desc{D3D12_QUERY_HEAP_TYPE_TIMESTAMP, 3};
        for (auto &j : jobs) {
            check(fx.device->CreateQueryHeap(&desc, IID_PPV_ARGS(&j.timer)));
            j.readback = Dispatch::buffer(fx.device.Get(), 3 * sizeof(UINT64), true);
        }
    }
    U support(U format) {
        if ((fx.variants.color == FX_COLOR_SCRGB && format != dxgiFormats[Half]) ||
            (fx.variants.color == FX_COLOR_HDR10_PQ && format != dxgiFormats[RGB10])) return 0;
        if (std::find(dxgiFormats.begin(), dxgiFormats.begin() + Luma, format) == dxgiFormats.begin() + Luma)
            return 0;
        D3D12_FEATURE_DATA_FORMAT_SUPPORT caps{DXGI_FORMAT(format)};
        check(fx.device->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT, &caps, sizeof(caps)));
        if (!(caps.Support1 & D3D12_FORMAT_SUPPORT1_TEXTURE2D)) return 0;
        U flags = (caps.Support1 & D3D12_FORMAT_SUPPORT1_SHADER_SAMPLE) ? FX_SDR_INPUT : 0;
        if (format != DXGI_FORMAT_B8G8R8A8_UNORM && (caps.Support2 & D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE))
            flags |= FX_SDR_OUTPUT;
        return flags;
    }
    Image validate(const Input &in, DXGI_FORMAT inputView = DXGI_FORMAT_UNKNOWN,
                   DXGI_FORMAT outputView = DXGI_FORMAT_UNKNOWN) {
        auto *d = fx.device.Get();
        check(d->GetDeviceRemovedReason());
        validateDevice(d, in.commands);
        if (in.commands->GetType() != type) throw std::invalid_argument("Wrong command list type");
        auto desc = in.current->GetDesc();
        bool explicitViews = inputView != DXGI_FORMAT_UNKNOWN;
        if (explicitViews) desc.Format = inputView;
        if (desc.Width < 32 || desc.Height < 32 || desc.Width > 16384 || desc.Height > 16384 ||
            !(support(desc.Format) & FX_SDR_INPUT))
            throw std::invalid_argument("Invalid D3D12 input");
        Format f = Format(std::find(dxgiFormats.begin(), dxgiFormats.end(), desc.Format) - dxgiFormats.begin());
        auto dst = dxgiFormats[outputFormat(f)];
        if (explicitViews && dst != outputView)
            throw std::invalid_argument("Incompatible D3D12 output view format");
        if (in.outputMask && !(support(dst) & FX_SDR_OUTPUT))
            throw std::invalid_argument("Unsupported D3D12 output");
        auto validateImage = [&](ID3D12Resource *image, bool output) {
            validateDevice(d, image);
            auto t = image->GetDesc();
            const auto view = output ? dst : desc.Format;
            if (t.Dimension != D3D12_RESOURCE_DIMENSION_TEXTURE2D || t.DepthOrArraySize != 1 ||
                t.MipLevels != 1 || t.SampleDesc.Count != 1 || t.Width != desc.Width ||
                t.Height != desc.Height ||
                (explicitViews ? !matchesView(t.Format, view) : t.Format != view) ||
                (output ? !(t.Flags & D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS)
                        : !!(t.Flags & D3D12_RESOURCE_FLAG_DENY_SHADER_RESOURCE)))
                throw std::invalid_argument("Invalid D3D12 texture");
        };
        validateImage(in.current, false);
        for (auto *image : in.outputs)
            if (image) validateImage(image, true);
        return {U(desc.Width), desc.Height, f};
    }
    std::array<std::unique_ptr<Slot12>, FXRT_SLOT_COUNT> consumers;
    std::shared_ptr<Snapshot> allocate(Image im, uint64_t available) {
        auto p = std::make_shared<Snapshot>();
        p->desc = im;
        D3D12_RESOURCE_DESC desc{
            D3D12_RESOURCE_DIMENSION_TEXTURE2D, 0, im.w, im.h, 1, 1, dxgiFormats[im.format], {1, 0},
            D3D12_TEXTURE_LAYOUT_UNKNOWN};
        p->bytes = fx.device->GetResourceAllocationInfo(0, 1, &desc).SizeInBytes;
        checkBudget(p->bytes, available);
        D3D12_HEAP_PROPERTIES heap{D3D12_HEAP_TYPE_DEFAULT};
        check(fx.device->CreateCommittedResource(&heap, D3D12_HEAP_FLAG_NONE, &desc,
                                                 D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE, nullptr,
                                                 IID_PPV_ARGS(&p->texture)));
        return p;
    }
    void bind(const Input &in, Snapshot &p, const float *times, Producer *motion) {
        auto &consumer = consumers[in.slot];
        if (motion) {
            auto *d = fx.device.Get();
            auto im = p.desc;
            if (!consumer || consumer->graph.w != im.w || consumer->graph.h != im.h ||
                consumer->graph.input != im.format)
                consumer = std::make_unique<Slot12>(d, im.w, im.h, im.format, fx.n, nullptr,
                                                    fx.pipelines, fx.variants, true);
            auto &images = consumer->images;
            images[0] = p.texture;
            images[1] = in.current;
            std::copy_n(in.outputs, FX_MAX_OUTPUTS, images.begin() + 2);
            images[consumer->graph.motion] = motion->images[motion->graph.motion];
            consumer->work.bind(d, consumer->graph, images);
        } else if (fxBindD3D12(&fx, in.slot, p.texture.Get(), in.current, in.outputs, FX_MAX_OUTPUTS, nullptr, 0))
            throw std::runtime_error(fxErrorD3D12());
        auto &slot = motion ? *consumer : *fx.slots[in.slot];
        if (times)
            slot.work.phases.prepare(slot.graph, in.multiplier - 1, [&](const Pass &p) {
                return fx.pipelines.get(fx.device.Get(), p);
            });
        if (times || slot.graph.phaseRate) {
            void *ptr;
            D3D12_RANGE noRead{};
            check(slot.work.constants->Map(0, &noRead, &ptr));
            slot.graph.updatePhases(ptr, in.multiplier, times);
            slot.work.constants->Unmap(0, nullptr);
        }
    }
    void encode(const Input &in, Snapshot &p, U mask, bool timed, rt::Stage stage) {
        auto cmd = in.commands;
        auto &j = jobs[in.slot];
        const bool compose = stage == rt::Stage::Compose;
        if (mask || stage == rt::Stage::Estimate) {
            auto &slot = compose ? *consumers[in.slot] : *fx.slots[in.slot];
            slot.work.record(cmd, slot.graph, slot.images, in.multiplier, mask,
                             timed ? j.timer.Get() : nullptr);
            if (timed)
                cmd->ResolveQueryData(j.timer.Get(), D3D12_QUERY_TYPE_TIMESTAMP, 0, 3, j.readback.Get(), 0);
        }
        if (compose) return;
        constexpr auto read = D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
        transition(cmd, in.current, read, D3D12_RESOURCE_STATE_COPY_SOURCE);
        transition(cmd, p.texture.Get(), read, D3D12_RESOURCE_STATE_COPY_DEST);
        cmd->CopyResource(p.texture.Get(), in.current);
        transition(cmd, p.texture.Get(), D3D12_RESOURCE_STATE_COPY_DEST, read);
        transition(cmd, in.current, D3D12_RESOURCE_STATE_COPY_SOURCE, read);
    }
    bool complete(U i) {
        auto value = jobs[i].fence->GetCompletedValue();
        if (value == UINT64_MAX) throw rt::DeviceLost("D3D12 device lost");
        return value >= jobs[i].value;
    }
    bool timing(U i, FxRtTiming &t) {
        UINT64 *ticks = nullptr;
        auto &buffer = jobs[i].readback;
        check(buffer->Map(0, nullptr, reinterpret_cast<void **>(&ticks)));
        bool valid = ticks[0] <= ticks[1] && ticks[1] <= ticks[2];
        t.flowMs = (ticks[1] - ticks[0]) * (1000.0 / frequency);
        t.fusionMs = (ticks[2] - ticks[1]) * (1000.0 / frequency);
        D3D12_RANGE empty{};
        buffer->Unmap(0, &empty);
        return valid;
    }
    void unbind(U i) {
        jobs[i].fence.Reset();
        if (auto &consumer = consumers[i])
            for (auto &image : consumer->images) image.Reset();
        if (auto &slot = fx.slots[i])
            for (U j = 0; j <= slot->graph.n; ++j)
                slot->images[j].Reset();
    }
};
} // namespace

struct FxRtStream12 : rt::Stream<Native12> {
    using Stream::Stream;
};

namespace {
int32_t caps12(ID3D12CommandQueue *q, FxRtCaps *out) try {
    if (!q || !rt::fits(out)) return rt::fail(FXRT_INVALID, "Expected queue and caps");
    *out = {sizeof(*out)};
    auto type = q->GetDesc().Type;
    ComPtr<ID3D12Device> d;
    check(q->GetDevice(IID_PPV_ARGS(&d)));
    check(d->GetDeviceRemovedReason());
    D3D12_FEATURE_DATA_SHADER_MODEL sm{D3D_SHADER_MODEL_6_0};
    if ((type != D3D12_COMMAND_LIST_TYPE_DIRECT && type != D3D12_COMMAND_LIST_TYPE_COMPUTE) ||
        FAILED(d->CheckFeatureSupport(D3D12_FEATURE_SHADER_MODEL, &sm, sizeof(sm))) ||
        sm.HighestShaderModel < D3D_SHADER_MODEL_6_0)
        return rt::fail(FXRT_UNSUPPORTED, "Requires Direct/Compute and shader model 6.0");
    UINT64 hz = 0;
    out->flags = FXRT_CAP_FLOW | FXRT_CAP_SELECT | FXRT_CAP_SCRGB | FXRT_CAP_HDR10_PQ | FXRT_CAP_PHASES |
                 FXRT_CAP_CACHED_FLOW | FXRT_CAP_TYPED_VIEWS;
    if (SUCCEEDED(q->GetTimestampFrequency(&hz)) && hz) out->flags |= FXRT_CAP_TIMING;
    D3D12_FEATURE_DATA_FORMAT_SUPPORT luma{dxgiFormats[ByteLuma]};
    if (SUCCEEDED(d->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT, &luma, sizeof(luma))) &&
        (luma.Support1 & D3D12_FORMAT_SUPPORT1_SHADER_SAMPLE) &&
        (luma.Support2 & D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE)) out->flags |= FXRT_CAP_BALANCED;
    out->maxFlowMultiplier = FX_MAX_FLOW_MULTIPLIER;
    return FXRT_OK;
} catch (...) {
    return rt::exception();
}

int32_t create12(ID3D12CommandQueue *q, const FxRtConfig *c, uint64_t budget, FxRtStream12 **out) try {
    if (!out) return rt::fail(FXRT_INVALID, "Expected stream destination");
    *out = nullptr;
    Variants v;
    if (auto rc = rt::configure(c, v)) return rc;
    if (v.bgraOutput)
        return rt::fail(FXRT_UNSUPPORTED, "FXRT_BGRA_OUTPUT is Vulkan only");
    FxRtCaps caps{sizeof(caps)};
    if (auto rc = caps12(q, &caps)) return rc;
    ComPtr<ID3D12Device> d;
    check(q->GetDevice(IID_PPV_ARGS(&d)));
    if (v.compactLuma) {
        v.compactLuma = (caps.flags & FXRT_CAP_BALANCED) != 0;
        if (!v.compactLuma && !v.performance)
            return rt::fail(FXRT_UNSUPPORTED, "Balanced luminance unavailable on this device");
    }
    auto s = std::make_unique<FxRtStream12>(d.Get(), q);
    s->budget = budget;
    s->gpu.fx.variants = v;
    s->timed = (c->options & FXRT_TIMING) && (caps.flags & FXRT_CAP_TIMING);
    if (s->timed) s->gpu.timers(q);
    *out = s.release();
    return FXRT_OK;
} catch (...) {
    return rt::exception();
}

int32_t submitted12(FxRtStream12 *s, U i, ID3D12Fence *fence, uint64_t value) try {
    if (!s || i >= FXRT_SLOT_COUNT || s->staged != i || !fence || !value || value == UINT64_MAX)
        return rt::fail(FXRT_INVALID, "Expected staged slot and completion fence");
    validateDevice(s->gpu.fx.device.Get(), fence);
    s->gpu.jobs[i].fence = fence;
    s->gpu.jobs[i].value = value;
    s->commit(i);
    return FXRT_OK;
} catch (...) {
    return rt::exception();
}
} // namespace

int32_t fxRecordFlowD3D12(FxRtStream12 *s, const FxRtInput12 *in, FxRtResult *out) {
    return rt::Api<FxRtStream12>::recordFlow(s, in, out);
}

int32_t fxRecordComposeD3D12(FxRtStream12 *s, const FxRtInput12 *in,
                             const FxRtPhases *phases, FxRtResult *out) {
    return rt::Api<FxRtStream12>::recordCompose(s, in, phases, out);
}

int32_t fxRecordPhasesD3D12(FxRtStream12 *s, const FxRtInput12 *in,
                              const FxRtPhases *phases, FxRtResult *out) {
    return rt::Api<FxRtStream12>::recordPhases(s, in, phases, out);
}

int32_t fxRecordViewsD3D12(FxRtStream12 *s, const FxRtInput12 *in, U inputFormat, U outputFormat,
                            const FxRtPhases *phases, FxRtResult *out) {
    if (!rt::fits(out)) return rt::fail(FXRT_INVALID, "Expected FxRtResult");
    *out = {sizeof(*out)};
    if (!inputFormat || !outputFormat)
        return rt::fail(FXRT_INVALID, "Explicit typed DXGI formats required");
    FxRtInput12 batch;
    const float *times = nullptr;
    if (phases) {
        if (!fxphase::prepare(in, phases, batch, times))
            return rt::fail(FXRT_INVALID, "Invalid view phases");
        in = &batch;
    }
    return rt::Api<FxRtStream12>::recordBatch(s, in, out, times, rt::Stage::Batch,
                                                 DXGI_FORMAT(inputFormat), DXGI_FORMAT(outputFormat));
}

int32_t fxGetRealtimeApiD3D12(U abi, FxRtApi12 *api) {
    if (!rt::fits(api)) return rt::fail(FXRT_INVALID, "Expected full API table");
    *api = {sizeof(*api)};
    if (abi != FXRT_ABI_V2) return rt::fail(FXRT_ABI_MISMATCH, "Unsupported ABI");
    using A = rt::Api<FxRtStream12>;
    *api = {sizeof(*api), abi,       caps12,   create12,   A::query, A::record, submitted12,
            A::cancel,    A::retire, A::reset, A::destroy, A::error, A::poll,   A::bytes};
    return FXRT_OK;
}
