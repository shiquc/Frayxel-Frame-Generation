// Uses the same VkDevice, queue family and command buffer as the host.
namespace {
constexpr VkFormatFeatureFlags inputFeatures = VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT |
    VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT | VK_FORMAT_FEATURE_TRANSFER_SRC_BIT |
    VK_FORMAT_FEATURE_TRANSFER_DST_BIT;

// BGRA8 is outside the formats guaranteed by shaderStorageImageWriteWithoutFormat.
// Check the per-format write flag once during capability discovery, never per frame.
bool supportsBgraOutput(VkPhysicalDevice gpu, U apiVersion) {
#ifdef VK_KHR_format_feature_flags2
    if (apiVersion < VK_MAKE_VERSION(1, 3, 0)) {
        U count = 0;
        if (vkEnumerateDeviceExtensionProperties(gpu, nullptr, &count, nullptr) != VK_SUCCESS || !count)
            return false;
        std::vector<VkExtensionProperties> extensions(count);
        if (vkEnumerateDeviceExtensionProperties(gpu, nullptr, &count, extensions.data()) != VK_SUCCESS)
            return false;
        if (std::none_of(extensions.begin(), extensions.end(), [](const auto &ext) {
                return std::strcmp(ext.extensionName, VK_KHR_FORMAT_FEATURE_FLAGS_2_EXTENSION_NAME) == 0;
            })) return false;
    }
    VkFormatProperties3KHR flags{VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_3_KHR};
    VkFormatProperties2 props{VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_2, &flags};
    vkGetPhysicalDeviceFormatProperties2(gpu, VK_FORMAT_B8G8R8A8_UNORM, &props);
    constexpr auto required = inputFeatures | VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT |
                              VK_FORMAT_FEATURE_2_STORAGE_WRITE_WITHOUT_FORMAT_BIT_KHR;
    return (flags.optimalTilingFeatures & required) == required;
#else
    return false;
#endif
}

struct NativeVk {
    using Input = FxRtInputVk;
    using Producer = SlotVk;
    struct Snapshot : rt::History {
        VkDevice device{};
        VkImage image{};
        VkImage handle() const { return image; }
        VkDeviceMemory memory{};
        ~Snapshot() {
            vkDestroyImage(device, image, nullptr);
            vkFreeMemory(device, memory, nullptr);
        }
    };
    FxVulkan fx;
    VkFence fences[FXRT_SLOT_COUNT]{};
    VkQueryPool pool{};
    uint64_t tickMask = 0;
    double msPerTick = 0;

    NativeVk(VkPhysicalDevice gpu, VkDevice device) {
        fx.gpu = gpu;
        fx.d = device;
        fx.n = FX_MAX_FLOW_MULTIPLIER;
        VkPhysicalDeviceProperties props{};
        vkGetPhysicalDeviceProperties(gpu, &props);
        fx.maxSize = std::min(16384u, props.limits.maxImageDimension2D);
        msPerTick = props.limits.timestampPeriod * 1e-6;
        fx.initialize();
    }
    ~NativeVk() { vkDestroyQueryPool(fx.d, pool, nullptr); }
    bool timers(U bits) {
        if (!bits || bits > 64 || !(msPerTick > 0)) return false;
        tickMask = UINT64_MAX >> (64 - bits);
        VkQueryPoolCreateInfo ci{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
        ci.queryType = VK_QUERY_TYPE_TIMESTAMP;
        ci.queryCount = 3 * FXRT_SLOT_COUNT;
        auto rc = vkCreateQueryPool(fx.d, &ci, nullptr, &pool);
        if (rc == VK_ERROR_DEVICE_LOST) throw rt::DeviceLost("Vulkan device lost");
        if (rc != VK_SUCCESS) pool = VK_NULL_HANDLE;
        return rc == VK_SUCCESS;
    }
    // Device, color mode and BGRA output policy are immutable for the stream.
    std::array<U, Luma> formatFlags{};
    U support(U format) const {
        const auto index = std::find(vkFormats, vkFormats + Luma, format) - vkFormats;
        return index < Luma ? formatFlags[index] : 0;
    }
    U probeFormat(U format) const {
        if ((fx.variants.color == FX_COLOR_SCRGB && format != vkFormats[Half]) ||
            (fx.variants.color == FX_COLOR_HDR10_PQ && format != vkFormats[RGB10])) return 0;
        VkFormatProperties props{};
        vkGetPhysicalDeviceFormatProperties(fx.gpu, VkFormat(format), &props);
        auto f = props.optimalTilingFeatures;
        U flags = (f & inputFeatures) == inputFeatures ? FX_SDR_INPUT : 0;
        if ((format != VK_FORMAT_B8G8R8A8_UNORM || fx.variants.bgraOutput) &&
            (f & VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT))
            flags |= FX_SDR_OUTPUT;
        return flags;
    }
    Image validate(const Input &in) {
        if (std::min(in.width, in.height) < 32 || std::max(in.width, in.height) > fx.maxSize ||
            !(support(in.format) & FX_SDR_INPUT))
            throw std::invalid_argument("Invalid Vulkan input");
        Format f = Format(std::find(vkFormats, vkFormats + Luma, in.format) - vkFormats);
        Format out = outputFormat(f, fx.variants.bgraOutput);
        if (in.outputMask && !(support(vkFormats[out]) & FX_SDR_OUTPUT))
            throw std::invalid_argument("Unsupported Vulkan output");
        return {in.width, in.height, f};
    }
    std::array<std::unique_ptr<SlotVk>, FXRT_SLOT_COUNT> consumers;
    std::shared_ptr<Snapshot> allocate(Image im, uint64_t available) {
        auto p = std::make_shared<Snapshot>();
        p->device = fx.d;
        p->desc = im;
        VkImageCreateInfo ci{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
        ci.imageType = VK_IMAGE_TYPE_2D;
        ci.format = vkFormats[im.format];
        ci.extent = {im.w, im.h, 1};
        ci.mipLevels = ci.arrayLayers = 1;
        ci.samples = VK_SAMPLE_COUNT_1_BIT;
        ci.usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
        check(vkCreateImage(fx.d, &ci, nullptr, &p->image));
        VkMemoryRequirements req;
        vkGetImageMemoryRequirements(fx.d, p->image, &req);
        p->bytes = req.size;
        checkBudget(p->bytes, available);
        VkResources allocator;
        allocator.gpu = fx.gpu;
        allocator.d = fx.d;
        allocator.allocate(req, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, p->memory, p->image);
        check(vkBindImageMemory(fx.d, p->image, p->memory, 0));
        return p;
    }
    void bind(const Input &in, Snapshot &p, const float *times, Producer *motion) {
        auto &consumer = consumers[in.slot];
        if (motion) {
            auto im = p.desc;
            if (!consumer || consumer->graph.w != im.w || consumer->graph.h != im.h ||
                consumer->graph.input != im.format) {
                auto next = std::make_unique<SlotVk>(fx, im.w, im.h, im.format, true);
                next->textures.resize(fx.n + 1);
                next->prepare(fx);
                consumer.swap(next);
            }
            std::array<VkImage, FX_MAX_FLOW_MULTIPLIER + 1> images{p.image, in.current};
            std::copy_n(in.outputs, FX_MAX_OUTPUTS, images.begin() + 2);
            consumer->rebind(images);
        } else if (fxBindVulkan(&fx, in.slot, in.width, in.height, in.format, p.image, in.current,
                                in.outputs, FX_MAX_OUTPUTS, VK_NULL_HANDLE))
            throw std::runtime_error(fxErrorVulkan());
        auto &slot = motion ? *consumer : *fx.slots[in.slot];
        if (times)
            slot.phases.prepare(slot.graph, in.multiplier - 1, [&](const Pass &p) { return fx.get(p); });
        if (times || slot.graph.phaseRate) {
            void *ptr;
            check(vkMapMemory(fx.d, slot.constants.memory, 0, VK_WHOLE_SIZE, 0, &ptr));
            slot.graph.updatePhases(ptr, in.multiplier, times);
            vkUnmapMemory(fx.d, slot.constants.memory);
        }
        // Resolve the custom midpoint split before updating the selected sets.
        const auto field = motion ? motion->textures[motion->graph.motion].view : VK_NULL_HANDLE;
        slot.descriptors(fx.sampler, field, in.multiplier, in.outputMask);
    }
    void encode(const Input &in, Snapshot &p, U mask, bool timed, rt::Stage stage) {
        auto cmd = in.commands;
        const bool compose = stage == rt::Stage::Compose;
        if (mask || stage == rt::Stage::Estimate) {
            auto &slot = compose ? *consumers[in.slot] : *fx.slots[in.slot];
            slot.cmd = cmd;
            slot.record(slot.graph, in.multiplier, mask, timed ? pool : VK_NULL_HANDLE, 3 * in.slot);
            slot.cmd = VK_NULL_HANDLE;
        }
        if (compose) return;
        constexpr auto read = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
        constexpr auto src = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
        constexpr auto dst = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        VkImageMemoryBarrier b[2]{};
        for (auto &barrier : b) {
            barrier.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER;
            barrier.srcQueueFamilyIndex = barrier.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
            barrier.subresourceRange = color;
        }
        b[0].image = in.current;
        b[0].oldLayout = read;
        b[0].newLayout = src;
        b[0].srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT | VK_ACCESS_SHADER_READ_BIT;
        b[0].dstAccessMask = VK_ACCESS_TRANSFER_READ_BIT;
        b[1].image = p.image;
        b[1].oldLayout = VK_IMAGE_LAYOUT_UNDEFINED; // full overwrite, including warmup
        b[1].newLayout = dst;
        b[1].srcAccessMask = VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_TRANSFER_WRITE_BIT;
        b[1].dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0,
                             nullptr, 0, nullptr, 2, b);
        VkImageCopy copy{};
        copy.srcSubresource = copy.dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
        copy.extent = {in.width, in.height, 1};
        vkCmdCopyImage(cmd, in.current, src, p.image, dst, 1, &copy);
        for (auto &barrier : b) {
            barrier.oldLayout = barrier.newLayout;
            barrier.newLayout = read;
            barrier.srcAccessMask = barrier.dstAccessMask;
            barrier.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
        }
        vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 0,
                             nullptr, 0, nullptr, 2, b);
    }
    bool complete(U i) {
        auto rc = vkGetFenceStatus(fx.d, fences[i]);
        if (rc == VK_NOT_READY) return false;
        if (rc == VK_ERROR_DEVICE_LOST) throw rt::DeviceLost("Vulkan device lost");
        check(rc);
        return true;
    }
    bool timing(U i, FxRtTiming &t) {
        uint64_t ticks[3];
        auto rc = vkGetQueryPoolResults(fx.d, pool, 3 * i, 3, sizeof(ticks), ticks, sizeof(uint64_t),
                                        VK_QUERY_RESULT_64_BIT);
        if (rc == VK_ERROR_DEVICE_LOST) throw rt::DeviceLost("Vulkan device lost");
        if (rc != VK_SUCCESS) return false;
        t.flowMs = ((ticks[1] - ticks[0]) & tickMask) * msPerTick;
        t.fusionMs = ((ticks[2] - ticks[1]) & tickMask) * msPerTick;
        return true;
    }
    void unbind(U i) {
        fences[i] = VK_NULL_HANDLE;
        for (auto *slot : {fx.slots[i].get(), consumers[i].get()}) {
            if (!slot) continue;
            // The host may destroy/recycle its VkImages as soon as we retire.
            for (U j = 0; j <= slot->graph.n; ++j) {
                auto &t = slot->textures[j];
                vkDestroyImageView(fx.d, t.view, nullptr);
                t = {};
            }
        }
    }
};

U timestampBits(VkPhysicalDevice gpu, U family) {
    U n = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &n, nullptr);
    std::vector<VkQueueFamilyProperties> families(n);
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &n, families.data());
    if (family >= n || !(families[family].queueFlags & VK_QUEUE_COMPUTE_BIT))
        throw std::invalid_argument("Expected compute queue family");
    return families[family].timestampValidBits;
}
} // namespace

struct FxRtStreamVk : rt::Stream<NativeVk> {
    using Stream::Stream;
};

namespace {
int32_t capsVk(VkPhysicalDevice gpu, VkDevice d, U family, FxRtCaps *out) try {
    if (!gpu || !d || !rt::fits(out)) return rt::fail(FXRT_INVALID, "Expected device and caps");
    *out = {sizeof(*out)};
    VkPhysicalDeviceProperties props{};
    vkGetPhysicalDeviceProperties(gpu, &props);
    VkPhysicalDeviceFeatures features{};
    vkGetPhysicalDeviceFeatures(gpu, &features);
    if (props.apiVersion < VK_API_VERSION_1_1 || !features.shaderStorageImageWriteWithoutFormat ||
        sizeof(Settings) % props.limits.minUniformBufferOffsetAlignment)
        return rt::fail(FXRT_UNSUPPORTED, "Requires Vulkan 1.1, storage writes and compatible UBO alignment");
    if (!android_fx::supportsKernels(gpu, props.limits))
        return rt::fail(FXRT_UNSUPPORTED, "Need 16x16 compute, RG16F and RGBA16F storage and linear sampling");
    U bits = timestampBits(gpu, family);
    out->flags = FXRT_CAP_FLOW | FXRT_CAP_SELECT | FXRT_CAP_SCRGB | FXRT_CAP_HDR10_PQ | FXRT_CAP_PHASES |
                 FXRT_CAP_CACHED_FLOW;
    if (supportsBgraOutput(gpu, props.apiVersion)) out->flags |= FXRT_CAP_BGRA_OUTPUT;
    if (bits && bits <= 64 && props.limits.timestampPeriod > 0) out->flags |= FXRT_CAP_TIMING;
    VkFormatProperties luma{};
    vkGetPhysicalDeviceFormatProperties(gpu, vkFormats[ByteLuma], &luma);
    constexpr auto required = VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT | VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT |
                              VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT;
    if ((luma.optimalTilingFeatures & required) == required) out->flags |= FXRT_CAP_BALANCED;
    out->maxFlowMultiplier = FX_MAX_FLOW_MULTIPLIER;
    return FXRT_OK;
} catch (...) {
    return rt::exception();
}

int32_t createVk(VkPhysicalDevice gpu, VkDevice d, U family, const FxRtConfig *c, uint64_t budget,
                 FxRtStreamVk **out) try {
    if (!out) return rt::fail(FXRT_INVALID, "Expected stream destination");
    *out = nullptr;
    Variants v;
    if (auto rc = rt::configure(c, v)) return rc;
    if (v.bgraOutput && v.color != FX_COLOR_SDR)
        return rt::fail(FXRT_INVALID, "BGRA output is SDR only");
    FxRtCaps caps{sizeof(caps)};
    if (auto rc = capsVk(gpu, d, family, &caps)) return rc;
    if (v.bgraOutput && !(caps.flags & FXRT_CAP_BGRA_OUTPUT))
        return rt::fail(FXRT_UNSUPPORTED, "BGRA8 input or unformatted storage writes unavailable");
    if (v.compactLuma) {
        v.compactLuma = (caps.flags & FXRT_CAP_BALANCED) != 0;
        if (!v.compactLuma && !v.performance)
            return rt::fail(FXRT_UNSUPPORTED, "Balanced luminance unavailable on this device");
    }
    auto s = std::make_unique<FxRtStreamVk>(gpu, d);
    s->budget = budget;
    s->gpu.fx.variants = v;
    for (U i = 0; i < Luma; ++i) s->gpu.formatFlags[i] = s->gpu.probeFormat(vkFormats[i]);
    s->timed = (c->options & FXRT_TIMING) && (caps.flags & FXRT_CAP_TIMING) &&
               s->gpu.timers(timestampBits(gpu, family));
    *out = s.release();
    return FXRT_OK;
} catch (...) {
    return rt::exception();
}

int32_t submittedVk(FxRtStreamVk *s, U i, VkFence fence) {
    if (!s || i >= FXRT_SLOT_COUNT || s->staged != i || !fence)
        return rt::fail(FXRT_INVALID, "Expected staged slot and completion fence");
    for (auto f : s->gpu.fences)
        if (f == fence) return rt::fail(FXRT_INVALID, "Retire previous slot before fence reuse");
    s->gpu.fences[i] = fence;
    s->commit(i);
    return FXRT_OK;
}
} // namespace

int32_t fxRecordFlowVulkan(FxRtStreamVk *s, const FxRtInputVk *in, FxRtResult *out) {
    return rt::Api<FxRtStreamVk>::recordFlow(s, in, out);
}

int32_t fxRecordComposeVulkan(FxRtStreamVk *s, const FxRtInputVk *in,
                             const FxRtPhases *phases, FxRtResult *out) {
    return rt::Api<FxRtStreamVk>::recordCompose(s, in, phases, out);
}

int32_t fxRecordPhasesVulkan(FxRtStreamVk *s, const FxRtInputVk *in,
                              const FxRtPhases *phases, FxRtResult *out) {
    return rt::Api<FxRtStreamVk>::recordPhases(s, in, phases, out);
}

int32_t fxGetRealtimeApiVulkan(U abi, FxRtApiVk *api) {
    if (!rt::fits(api)) return rt::fail(FXRT_INVALID, "Expected full API table");
    *api = {sizeof(*api)};
    if (abi != FXRT_ABI_V2) return rt::fail(FXRT_ABI_MISMATCH, "Unsupported ABI");
    using A = rt::Api<FxRtStreamVk>;
    *api = {sizeof(*api), abi,       capsVk,   createVk,   A::query, A::record, submittedVk,
            A::cancel,    A::retire, A::reset, A::destroy, A::error, A::poll,   A::bytes};
    return FXRT_OK;
}
