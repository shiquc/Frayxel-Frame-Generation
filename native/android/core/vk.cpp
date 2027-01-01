#include "scratch.h"
#include "frayxel_rt_vk.h"
// Select graph features from this exact bundle, including prebuilt shaders.
#include "spv.h"
#include "realtime_native.h"
#include "vk_resources.h"
#include "device_support.h"
#include <memory>
#include <map>

using namespace sdr;
static thread_local std::string errorVk;

static VkDescriptorSetLayoutBinding binding(U j) {
    VkDescriptorType type = j == 0   ? VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER
                            : j <= 4 ? VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE
                            : j == 5 ? VK_DESCRIPTOR_TYPE_SAMPLER
                                     : VK_DESCRIPTOR_TYPE_STORAGE_IMAGE;
    return {j == 9 ? 10u : j, type, 1, VK_SHADER_STAGE_COMPUTE_BIT, nullptr};
}
struct FxVulkan {
    VkDevice d{};
    VkPhysicalDevice gpu{};
    U n, maxSize;
    Variants variants;
    uint64_t limit = 0;
    std::vector<float> weights;
    std::map<std::string, VkPipeline> shaders;
    std::array<std::shared_ptr<struct SlotVk>, FXVK_SLOT_COUNT> slots;
    VkDescriptorSetLayout layout{};
    VkPipelineLayout root{};
    VkSampler sampler{};

    ~FxVulkan();
    void initialize() {
        VkSamplerCreateInfo si{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
        si.magFilter = si.minFilter = VK_FILTER_LINEAR;
        si.addressModeU = si.addressModeV = si.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
        check(vkCreateSampler(d, &si, nullptr, &sampler));
        VkDescriptorSetLayoutBinding bindings[10]{};
        for (U j = 0; j < 10; ++j)
            bindings[j] = binding(j);
        VkDescriptorSetLayoutCreateInfo li{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
        li.bindingCount = 10;
        li.pBindings = bindings;
        check(vkCreateDescriptorSetLayout(d, &li, nullptr, &layout));
        VkPipelineLayoutCreateInfo pl{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
        pl.setLayoutCount = 1;
        pl.pSetLayouts = &layout;
        check(vkCreatePipelineLayout(d, &pl, nullptr, &root));
    }
    VkPipeline get(const Pass &pass) {
        auto &dest = shaders[pass.name];
        if (dest) return dest;
        auto code = kernel(pass.name);
        VkShaderModuleCreateInfo mi{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        mi.codeSize = code.size;
        mi.pCode = reinterpret_cast<const U *>(code.data);
        VkShaderModule module;
        check(vkCreateShaderModule(d, &mi, nullptr, &module));
        VkComputePipelineCreateInfo ci{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
        ci.layout = root;
        ci.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        ci.stage.module = module;
        ci.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
        ci.stage.pName = pass.entry;
        VkResult rc = vkCreateComputePipelines(d, VK_NULL_HANDLE, 1, &ci, nullptr, &dest);
        vkDestroyShaderModule(d, module, nullptr);
        check(rc);
        return dest;
    }
};

struct SlotVk : VkResources {
    Graph graph;
    Buffer constants{};
    VkDescriptorPool pool{};
    VkPipelineLayout root{};
    std::vector<VkDescriptorSet> sets;
    std::vector<VkPipeline> pipelines;
    PhasePipelines<VkPipeline> phases;
    bool used = false;

    SlotVk(FxVulkan &owner, U w, U h, Format f, bool composeOnly = false)
        : graph(w, h, f, owner.n, owner.weights.empty() ? nullptr : owner.weights.data(), owner.variants, composeOnly),
          root(owner.root) {
        d = owner.d;
        gpu = owner.gpu;
    }
    ~SlotVk() {
        vkDestroyDescriptorPool(d, pool, nullptr);
        releaseImages();
        vkDestroyBuffer(d, constants.handle, nullptr);
        vkFreeMemory(d, constants.memory, nullptr);
    }

    void prepare(FxVulkan &owner) {
        auto &p = graph;
        const U count = U(p.passes.size());
        VkDescriptorPoolSize sizes[]{{VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, count},
                                     {VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 4 * count},
                                     {VK_DESCRIPTOR_TYPE_SAMPLER, count},
                                     {VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, 4 * count}};
        VkDescriptorPoolCreateInfo pi{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
        pi.poolSizeCount = 4;
        pi.pPoolSizes = sizes;
        pi.maxSets = count;
        check(vkCreateDescriptorPool(d, &pi, nullptr, &pool));
        std::vector<Settings> params;
        for (const auto &pass : p.passes)
            params.push_back(pass.data);
        buffer(constants, count * sizeof(Settings), VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT, params.data());
        sets.resize(count);
        pipelines.resize(count);
        for (U i = 0; i < count; ++i) {
            const auto &pass = p.passes[i];
            VkDescriptorSetAllocateInfo ai{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
            ai.descriptorPool = pool;
            ai.descriptorSetCount = 1;
            ai.pSetLayouts = &owner.layout;
            check(vkAllocateDescriptorSets(d, &ai, &sets[i]));
            pipelines[i] = owner.get(pass);
            if (pass.rate == 2) phases.fixedMidpoint = pipelines[i];
        }
        if (!owner.variants.realtime) descriptors(owner.sampler);
    }

    void descriptors(VkSampler sampler, VkImageView motion = VK_NULL_HANDLE, U rate = 0, U mask = 0) {
        for (U i = 0; i < graph.passes.size(); ++i) {
            const auto &pass = graph.passes[i];
            // Use exactly the dispatch predicate. A skipped set may contain
            // retired views and must be rewritten before it is ever bound.
            if (!pass.selected(rate, mask, graph.midpoint)) continue;
            VkDescriptorBufferInfo ub{constants.handle, i * sizeof(Settings), sizeof(Settings)};
            VkDescriptorImageInfo infos[10]{};
            VkWriteDescriptorSet writes[10]{};
            for (U j = 0; j < 10; ++j) {
                auto &w = writes[j];
                w.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
                w.dstSet = sets[i];
                w.dstBinding = binding(j).binding;
                w.descriptorCount = 1;
                w.descriptorType = binding(j).descriptorType;
                if (!j)
                    w.pBufferInfo = &ub;
                else {
                    if (j == 5)
                        infos[j].sampler = sampler;
                    else {
                        U id = j <= 4 ? pass.inputs[j - 1] : pass.storage(j - 6);
                        if (j >= 6 && !id) id = pass.output;
                        infos[j].imageView = motion && id == graph.motion ? motion : textures[id].view;
                        infos[j].imageLayout =
                            j <= 4 ? VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL : VK_IMAGE_LAYOUT_GENERAL;
                    }
                    w.pImageInfo = &infos[j];
                }
            }
            vkUpdateDescriptorSets(d, 10, writes, 0, nullptr);
        }
    }
    // Make views before altering the existing set. If creation fails the
    // host can still record using the previous images.
    void rebind(const std::array<VkImage, FX_MAX_FLOW_MULTIPLIER + 1> &external) {
        std::array<VkImageView, FX_MAX_FLOW_MULTIPLIER + 1> views{};
        for (U i = 0; i <= graph.n; ++i) {
            if (!external[i] || textures[i].image == external[i]) continue;
            VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
            vi.image = external[i];
            vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
            vi.format = vkFormats[graph.images[i].format];
            vi.subresourceRange = color;
            auto rc = vkCreateImageView(d, &vi, nullptr, &views[i]);
            if (rc != VK_SUCCESS) {
                for (U j = 0; j < i; ++j)
                    vkDestroyImageView(d, views[j], nullptr);
                check(rc);
            }
        }
        for (U i = 0; i <= graph.n; ++i) {
            if (!views[i]) continue;
            vkDestroyImageView(d, textures[i].view, nullptr);
            textures[i].image = external[i];
            textures[i].view = views[i];
        }
        used = false;
    }

    void record(const Graph &p, U rate = 0, U mask = 0, VkQueryPool timer = VK_NULL_HANDLE, U base = 0) {
        bool flow = true;
        if (timer) {
            vkCmdResetQueryPool(cmd, timer, base, 3);
            vkCmdWriteTimestamp(cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, timer, base);
        }
        constexpr auto compute = VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT;
        for (U i = 0; i < p.passes.size(); ++i) {
            const auto &pass = p.passes[i];
            if (!pass.selected(rate, mask, p.midpoint)) continue;
            if (timer && flow && pass.slot == 2) {
                vkCmdWriteTimestamp(cmd, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, timer, base+1);
                flow = false;
            }
            // Only scratch images can discard their previous contents. The
            // compute dependency orders earlier reads before the next write.
            pass.forScratchWrites([&](U id) {
                barrier(id, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL, compute, compute, 0,
                        VK_ACCESS_SHADER_WRITE_BIT);
            });
            vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, phases.select(p, pass, pipelines[i]));
            vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, root, 0, 1, &sets[i], 0, nullptr);
            vkCmdDispatch(cmd, pass.x, pass.y, 1);
            pass.forScratchWrites([&](U id) {
                barrier(id, VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, compute,
                        compute, VK_ACCESS_SHADER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT);
            });
        }
        if (timer && flow) vkCmdWriteTimestamp(cmd, compute, timer, base+1);
        if (timer) vkCmdWriteTimestamp(cmd, compute, timer, base+2);
    }
};

FxVulkan::~FxVulkan() {
    for (auto &slot : slots)
        slot.reset();
    for (auto &entry : shaders)
        vkDestroyPipeline(d, entry.second, nullptr);
    vkDestroyPipelineLayout(d, root, nullptr);
    vkDestroyDescriptorSetLayout(d, layout, nullptr);
    vkDestroySampler(d, sampler, nullptr);
}

static bool ready(FxVulkan *fx, U slot, VkFence fence) {
    if (!fx || slot >= fx->slots.size()) throw std::invalid_argument("Invalid Vulkan slot");
    if (!fx->slots[slot] || !fx->slots[slot]->used) return true;
    if (!fence) throw std::invalid_argument("Missing completion fence");
    auto rc = vkGetFenceStatus(fx->d, fence);
    if (rc == VK_NOT_READY) return false;
    check(rc);
    return true;
}
int fxReleaseSlotVulkan(FxVulkan *fx, U slot, VkFence fence) try {
    if (!ready(fx, slot, fence)) return 1;
    fx->slots[slot].reset();
    return 0;
} catch (const std::exception &e) {
    errorVk = e.what();
    return -1;
}

int fxBindVulkan(FxVulkan *fx, U slot, U w, U h, VkFormat input, VkImage a, VkImage b, const VkImage *outputs,
                 U count, VkFence fence) try {
    if (!fx || !a || !b || !outputs || count != fx->n - 1)
        throw std::invalid_argument("Expected two inputs and multiplier-1 outputs");
    if (!ready(fx, slot, fence)) return 1;
    auto it = std::find(vkFormats, vkFormats + Luma, input);
    if (it == vkFormats + Luma || std::min(w, h) < 32 || std::max(w, h) > fx->maxSize)
        throw std::invalid_argument("Unsupported Vulkan size or format");
    Format format = Format(it - vkFormats);
    std::array<VkImage, FX_MAX_FLOW_MULTIPLIER + 1> external{a, b};
    for (U i = 2; i <= fx->n; ++i) {
        if (fx->variants.realtime && !outputs[i-2]) continue;
        if (!outputs[i - 2]) throw std::invalid_argument("Missing Vulkan output");
        for (U j = 0; j < i; ++j)
            if (outputs[i - 2] == external[j]) throw std::invalid_argument("Aliased Vulkan texture");
        external[i] = outputs[i - 2];
    }
    auto &current = fx->slots[slot];
    if (current && current->graph.w == w && current->graph.h == h && current->graph.input == format) {
        current->rebind(external);
        if (!fx->variants.realtime) current->descriptors(fx->sampler);
    } else {
        auto next = std::make_shared<SlotVk>(*fx, w, h, format);
        next->textures.resize(fx->n + 1);
        for (U i = 0; i <= fx->n; ++i)
            next->textures[i].image = external[i];
        next->images(next->graph, false, remaining(fx), fx->variants.realtime);
        next->prepare(*fx);
        current.swap(next);
    }
    return 0;
} catch (const std::exception &e) {
    errorVk = e.what();
    return -1;
}

uint64_t fxScratchBytesVulkan(const FxVulkan *fx) { return fx ? usage(fx) : 0; }
int fxSetScratchLimitVulkan(FxVulkan *fx, uint64_t limit) {
    if (!fx || (limit && usage(fx) > limit)) {
        errorVk = "Invalid context or scratch limit below live usage";
        return -1;
    }
    fx->limit = limit;
    return 0;
}

FxVulkan *fxCreateVulkan(VkPhysicalDevice physical, VkDevice device, U w, U h, VkFormat input, VkImage a,
                         VkImage b, U n, const VkImage *outputs, U count, const float *weights) {
    return fxCreateBudgetedVulkan(physical, device, w, h, input, a, b, n, outputs, count, weights, 0);
}

FxVulkan *fxCreateBudgetedVulkan(VkPhysicalDevice physical, VkDevice device, U w, U h, VkFormat input, VkImage a,
                                 VkImage b, U n, const VkImage *outputs, U count, const float *weights,
                                 uint64_t limit) {
    return fxCreateVulkanEx(physical, device, w, h, input, a, b, n, outputs, count, weights, limit, FX_COLOR_SDR);
}

FxVulkan *fxCreateVulkanEx(VkPhysicalDevice physical, VkDevice device, U w, U h, VkFormat input, VkImage a,
                                 VkImage b, U n, const VkImage *outputs, U count, const float *weights,
                                 uint64_t limit, U color) try {
    if (color > FX_COLOR_HDR10_PQ || (color && weights))
        throw std::invalid_argument("Invalid encoding or model with HDR");
    if (!physical || !device || !a || !b || !outputs || n < 2 || n > FX_MAX_FLOW_MULTIPLIER || count != n - 1)
        throw std::invalid_argument("Expected a Vulkan device, two inputs and multiplier-1 outputs");
    auto it = std::find(vkFormats, vkFormats + Luma, input);
    if (it == vkFormats + Luma) throw std::invalid_argument("Unsupported Vulkan SDR format");
    VkPhysicalDeviceProperties props{};
    vkGetPhysicalDeviceProperties(physical, &props);
    VkPhysicalDeviceFeatures features{};
    vkGetPhysicalDeviceFeatures(physical, &features);
    if (props.apiVersion < VK_API_VERSION_1_1 || !features.shaderStorageImageWriteWithoutFormat ||
        sizeof(Settings) % props.limits.minUniformBufferOffsetAlignment ||
        std::max(w, h) > props.limits.maxImageDimension2D)
        throw std::invalid_argument("Vulkan device does not meet image or uniform buffer requirements");
    if (!android_fx::supportsKernels(physical, props.limits))
        throw std::invalid_argument("Need 16x16 compute, RG16F and RGBA16F storage and linear sampling");
    if (weights && n != 2) throw std::invalid_argument("The model requires 2x");
    auto fx = std::make_unique<FxVulkan>();
    fx->gpu = physical;
    fx->d = device;
    fx->maxSize = std::min(16384u, props.limits.maxImageDimension2D);
    fx->n = n;
    if (weights) fx->weights.assign(weights, weights + 121);
    fx->initialize();
    fx->variants.color = color;
    fx->limit = limit;
    if (fxBindVulkan(fx.get(), 0, w, h, input, a, b, outputs, count, VK_NULL_HANDLE)) return nullptr;
    return fx.release();
} catch (const std::exception &e) {
    errorVk = e.what();
    return nullptr;
}

int fxRecordVulkan(FxVulkan *fx, VkCommandBuffer commands) { return fxRecordSlotVulkan(fx, 0, commands); }
int fxRecordSlotVulkan(FxVulkan *fx, U slot, VkCommandBuffer commands) {
    if (!fx || !commands || slot >= fx->slots.size() || !fx->slots[slot]) {
        errorVk = "Expected a bound slot and command buffer";
        return -1;
    }
    auto &active = *fx->slots[slot];
    active.cmd = commands;
    active.record(active.graph);
    active.cmd = VK_NULL_HANDLE;
    active.used = true;
    return 0;
}
void fxDestroyVulkan(FxVulkan *fx) { delete fx; }
const char *fxErrorVulkan() { return errorVk.c_str(); }

#include "realtime_vk.inl"
