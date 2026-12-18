#include "frayxel_vk.h"
#include "vk_resources.h"
#include "spv.h"
#include <memory>

using namespace sdr;
static thread_local std::string errorVk;

struct FxVulkan : VkResources {
    Graph graph;
    Buffer constants{};
    VkDescriptorSetLayout layout{};
    VkDescriptorPool pool{};
    VkPipelineLayout root{};
    VkSampler sampler{};

    std::vector<VkDescriptorSet> sets;
    std::vector<VkPipeline> pipelines;

    FxVulkan(U w, U h, Format f, U n, const float *weights) : graph(w, h, f, n, weights) {}
    ~FxVulkan() {
        if (!d) return;
        for (size_t i = 0; i < pipelines.size(); ++i)
            if (std::find(pipelines.begin(), pipelines.begin() + i, pipelines[i]) == pipelines.begin() + i)
                vkDestroyPipeline(d, pipelines[i], nullptr);
        vkDestroyPipelineLayout(d, root, nullptr);
        vkDestroyDescriptorPool(d, pool, nullptr);
        vkDestroyDescriptorSetLayout(d, layout, nullptr);
        vkDestroySampler(d, sampler, nullptr);
        releaseImages();
        vkDestroyBuffer(d, constants.handle, nullptr);
        vkFreeMemory(d, constants.memory, nullptr);
    }

    void prepare(const Graph &p) {
        const U count = U(p.passes.size());
        VkSamplerCreateInfo si{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
        si.magFilter = si.minFilter = VK_FILTER_LINEAR;
        si.addressModeU = si.addressModeV = si.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
        check(vkCreateSampler(d, &si, nullptr, &sampler));
        VkDescriptorPoolSize sizes[]{{VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, count},
                                     {VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 4 * count},
                                     {VK_DESCRIPTOR_TYPE_SAMPLER, count},
                                     {VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, 4 * count}};
        VkDescriptorPoolCreateInfo pi{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
        pi.poolSizeCount = 4;
        pi.pPoolSizes = sizes;
        pi.maxSets = count;
        check(vkCreateDescriptorPool(d, &pi, nullptr, &pool));
        VkDescriptorSetLayoutBinding bindings[10]{};
        for (U j = 0; j < 10; ++j)
            bindings[j] = {j == 9 ? 10u : j, // u4. The offline gather pass owns u3.
                           sizes[j == 0   ? 0
                                 : j <= 4 ? 1
                                 : j == 5 ? 2
                                          : 3]
                               .type,
                           1, VK_SHADER_STAGE_COMPUTE_BIT, nullptr};
        VkDescriptorSetLayoutCreateInfo li{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
        li.bindingCount = 10;
        li.pBindings = bindings;
        check(vkCreateDescriptorSetLayout(d, &li, nullptr, &layout));
        VkPipelineLayoutCreateInfo pl{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
        pl.setLayoutCount = 1;
        pl.pSetLayouts = &layout;
        check(vkCreatePipelineLayout(d, &pl, nullptr, &root));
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
            ai.pSetLayouts = &layout;
            check(vkAllocateDescriptorSets(d, &ai, &sets[i]));
            VkDescriptorBufferInfo ub{constants.handle, i * sizeof(Settings), sizeof(Settings)};
            VkDescriptorImageInfo infos[10]{};
            VkWriteDescriptorSet writes[10]{};
            for (U j = 0; j < 10; ++j) {
                auto &w = writes[j];
                w.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
                w.dstSet = sets[i];
                w.dstBinding = bindings[j].binding;
                w.descriptorCount = 1;
                w.descriptorType = bindings[j].descriptorType;
                if (!j)
                    w.pBufferInfo = &ub;
                else {
                    if (j == 5)
                        infos[j].sampler = sampler;
                    else {
                        U id = j <= 4 ? pass.inputs[j - 1] : pass.output;
                        if (j == 9 && pass.mirror) id = pass.mirror;
                        infos[j].imageView = textures[id].view;
                        infos[j].imageLayout =
                            j <= 4 ? VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL : VK_IMAGE_LAYOUT_GENERAL;
                    }
                    w.pImageInfo = &infos[j];
                }
            }
            vkUpdateDescriptorSets(d, 10, writes, 0, nullptr);
            auto prev = std::find_if(p.passes.begin(), p.passes.begin() + i,
                                     [&](const Pass &other) { return !std::strcmp(other.name, pass.name); });
            if (prev != p.passes.begin() + i) {
                pipelines[i] = pipelines[prev - p.passes.begin()];
                continue;
            }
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
            VkResult rc = vkCreateComputePipelines(d, VK_NULL_HANDLE, 1, &ci, nullptr, &pipelines[i]);
            vkDestroyShaderModule(d, module, nullptr);
            check(rc);
        }
    }

    void record(const Graph &p) {
        constexpr auto compute = VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT;
        for (U i = 0; i < p.passes.size(); ++i) {
            const auto &pass = p.passes[i];
            // Only scratch images can discard their previous contents. The
            // compute dependency orders earlier reads before the next write.
            if (pass.slot != 2)
                barrier(pass.output, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL, compute, compute, 0,
                        VK_ACCESS_SHADER_WRITE_BIT);
            vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipelines[i]);
            vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, root, 0, 1, &sets[i], 0, nullptr);
            vkCmdDispatch(cmd, pass.x, pass.y, 1);
            if (pass.slot != 2)
                barrier(pass.output, VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, compute,
                        compute, VK_ACCESS_SHADER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT);
        }
    }
};
FxVulkan *fxCreateVulkan(VkPhysicalDevice physical, VkDevice device, U w, U h, VkFormat input, VkImage a,
                         VkImage b, U n, const VkImage *outputs, U count, const float *weights) try {
    if (!physical || !device || !a || !b || !outputs || n < 2 || n > 4 || count != n - 1)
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
    auto fx = std::make_unique<FxVulkan>(w, h, Format(it - vkFormats), n, weights);
    fx->gpu = physical;
    fx->d = device;
    fx->textures.resize(n + 1);
    fx->textures[0].image = a;
    fx->textures[1].image = b;
    for (U i = 2; i <= n; ++i) {
        if (!outputs[i - 2]) throw std::invalid_argument("Missing Vulkan output");
        for (U j = 0; j < i; ++j)
            if (outputs[i - 2] == fx->textures[j].image) throw std::invalid_argument("Aliased Vulkan output");
        fx->textures[i].image = outputs[i - 2];
    }
    fx->images(fx->graph, false);
    fx->prepare(fx->graph);
    return fx.release();
} catch (const std::exception &e) {
    errorVk = e.what();
    return nullptr;
}

int fxRecordVulkan(FxVulkan *fx, VkCommandBuffer commands) {
    if (!fx || !commands) {
        errorVk = "Expected a Vulkan context and command buffer";
        return -1;
    }
    fx->cmd = commands;
    fx->record(fx->graph);
    fx->cmd = VK_NULL_HANDLE;
    return 0;
}
void fxDestroyVulkan(FxVulkan *fx) { delete fx; }
const char *fxErrorVulkan() { return errorVk.c_str(); }
