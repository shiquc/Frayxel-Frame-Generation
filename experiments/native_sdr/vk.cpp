#include "plan.h"
#include <vulkan/vulkan.h>

using namespace sdr;
constexpr VkFormat formats[]{VK_FORMAT_R8G8B8A8_UNORM,           VK_FORMAT_B8G8R8A8_UNORM,
                             VK_FORMAT_A2B10G10R10_UNORM_PACK32, VK_FORMAT_R16G16B16A16_UNORM,
                             VK_FORMAT_R16G16B16A16_SFLOAT,      VK_FORMAT_R16G16_SFLOAT};
constexpr VkImageSubresourceRange color{VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
static void check(VkResult result) {
    if (result != VK_SUCCESS) throw std::runtime_error("Vulkan failure " + std::to_string(result));
}

struct Texture {
    VkImage image{};
    VkImageView view{};
    VkDeviceMemory memory{};
};
struct Buffer {
    VkBuffer handle{};
    VkDeviceMemory memory{};
};

struct Probe {
    VkInstance instance{};
    VkPhysicalDevice gpu{};
    VkDevice d{};
    VkQueue queue{};
    VkCommandPool commands{};
    VkCommandBuffer cmd{};
    VkDescriptorSetLayout layout{};
    VkDescriptorPool pool{};
    VkPipelineLayout root{};
    VkSampler sampler{};
    std::vector<Texture> textures;
    std::vector<VkDescriptorSet> sets;
    std::vector<VkPipeline> pipelines;
    Buffer constants, upload, readback;

    ~Probe() {
        if (d) {
            vkDeviceWaitIdle(d);
            vkDestroyCommandPool(d, commands, nullptr);
            for (auto pipeline : pipelines)
                vkDestroyPipeline(d, pipeline, nullptr);
            vkDestroyPipelineLayout(d, root, nullptr);
            vkDestroyDescriptorPool(d, pool, nullptr);
            vkDestroyDescriptorSetLayout(d, layout, nullptr);
            vkDestroySampler(d, sampler, nullptr);
            for (auto &t : textures) {
                vkDestroyImageView(d, t.view, nullptr);
                vkDestroyImage(d, t.image, nullptr);
                vkFreeMemory(d, t.memory, nullptr);
            }
            for (auto b : {constants, upload, readback}) {
                vkDestroyBuffer(d, b.handle, nullptr);
                vkFreeMemory(d, b.memory, nullptr);
            }
            vkDestroyDevice(d, nullptr);
        }
        if (instance) vkDestroyInstance(instance, nullptr);
    }

    void open(U adapter) {
        VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
        app.apiVersion = VK_API_VERSION_1_1;
        VkInstanceCreateInfo ci{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
        ci.pApplicationInfo = &app;
        check(vkCreateInstance(&ci, nullptr, &instance));
        U count = 0;
        check(vkEnumeratePhysicalDevices(instance, &count, nullptr));
        if (adapter >= count) throw std::runtime_error("Unknown Vulkan adapter");
        std::vector<VkPhysicalDevice> devices(count);
        check(vkEnumeratePhysicalDevices(instance, &count, devices.data()));
        gpu = devices.at(adapter);
        VkPhysicalDeviceProperties props{};
        vkGetPhysicalDeviceProperties(gpu, &props);
        std::cerr << props.deviceName << '\n';
        if (props.apiVersion < VK_API_VERSION_1_1 ||
            sizeof(Settings) % props.limits.minUniformBufferOffsetAlignment)
            throw std::runtime_error("Need Vulkan 1.1 and compatible UBO alignment");
        VkPhysicalDeviceFeatures features{};
        vkGetPhysicalDeviceFeatures(gpu, &features);
        if (!features.shaderStorageImageWriteWithoutFormat)
            throw std::runtime_error("Need storage image writes without format");
        VkPhysicalDeviceFeatures enabled{};
        enabled.shaderStorageImageWriteWithoutFormat = VK_TRUE;
        vkGetPhysicalDeviceQueueFamilyProperties(gpu, &count, nullptr);
        std::vector<VkQueueFamilyProperties> families(count);
        vkGetPhysicalDeviceQueueFamilyProperties(gpu, &count, families.data());
        U family = 0;
        while (family < count && !(families[family].queueFlags & VK_QUEUE_COMPUTE_BIT))
            ++family;
        if (family == count) throw std::runtime_error("No compute queue");
        float priority = 1;
        VkDeviceQueueCreateInfo q{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
        q.queueFamilyIndex = family;
        q.queueCount = 1;
        q.pQueuePriorities = &priority;
        VkDeviceCreateInfo dev{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
        dev.pEnabledFeatures = &enabled;
        dev.queueCreateInfoCount = 1;
        dev.pQueueCreateInfos = &q;
        check(vkCreateDevice(gpu, &dev, nullptr, &d));
        vkGetDeviceQueue(d, family, 0, &queue);
        VkCommandPoolCreateInfo cp{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
        cp.queueFamilyIndex = family;
        check(vkCreateCommandPool(d, &cp, nullptr, &commands));
        VkCommandBufferAllocateInfo alloc{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
        alloc.commandPool = commands;
        alloc.commandBufferCount = 1;
        check(vkAllocateCommandBuffers(d, &alloc, &cmd));
    }

    void allocate(VkMemoryRequirements req, VkMemoryPropertyFlags flags, VkDeviceMemory &mem) {
        VkPhysicalDeviceMemoryProperties props{};
        vkGetPhysicalDeviceMemoryProperties(gpu, &props);
        for (U i = 0; i < props.memoryTypeCount; ++i) {
            if (!(req.memoryTypeBits & (1u << i)) || (props.memoryTypes[i].propertyFlags & flags) != flags)
                continue;
            VkMemoryAllocateInfo info{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
            info.allocationSize = req.size;
            info.memoryTypeIndex = i;
            check(vkAllocateMemory(d, &info, nullptr, &mem));
            return;
        }
        throw std::runtime_error("Missing compatible memory type");
    }

    void buffer(Buffer &b, size_t length, VkBufferUsageFlags usage, const void *data = nullptr) {
        VkBufferCreateInfo ci{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        ci.size = length;
        ci.usage = usage;
        check(vkCreateBuffer(d, &ci, nullptr, &b.handle));
        VkMemoryRequirements req;
        vkGetBufferMemoryRequirements(d, b.handle, &req);
        allocate(req, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT, b.memory);
        check(vkBindBufferMemory(d, b.handle, b.memory, 0));
        if (data) {
            void *ptr;
            check(vkMapMemory(d, b.memory, 0, length, 0, &ptr));
            std::memcpy(ptr, data, length);
            vkUnmapMemory(d, b.memory);
        }
    }

    void images(const Plan &p) {
        textures.resize(p.images.size());
        for (U i = 0; i < textures.size(); ++i) {
            const auto im = p.images[i];
            auto &t = textures[i];
            bool input = i < 2, output = !input && i <= p.n;
            VkImageCreateInfo ci{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
            ci.imageType = VK_IMAGE_TYPE_2D;
            ci.format = formats[im.format];
            ci.extent = {im.w, im.h, 1};
            ci.mipLevels = ci.arrayLayers = 1;
            ci.samples = VK_SAMPLE_COUNT_1_BIT;
            ci.usage = input ? VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT
                             : VK_IMAGE_USAGE_STORAGE_BIT |
                                   (output ? VK_IMAGE_USAGE_TRANSFER_SRC_BIT : VK_IMAGE_USAGE_SAMPLED_BIT);
            VkFormatProperties props{};
            vkGetPhysicalDeviceFormatProperties(gpu, ci.format, &props);
            auto flags = props.optimalTilingFeatures;
            if ((!input && !(flags & VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT)) ||
                (!output && !(flags & VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT)))
                throw std::runtime_error("Missing storage or filtering for format " + std::to_string(ci.format));
            check(vkCreateImage(d, &ci, nullptr, &t.image));
            VkMemoryRequirements req;
            vkGetImageMemoryRequirements(d, t.image, &req);
            allocate(req, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, t.memory);
            check(vkBindImageMemory(d, t.image, t.memory, 0));
            VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
            vi.image = t.image;
            vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
            vi.format = ci.format;
            vi.subresourceRange = color;
            check(vkCreateImageView(d, &vi, nullptr, &t.view));
        }
    }

    void prepare(const Plan &p) {
        const U count = U(p.passes.size());
        VkSamplerCreateInfo si{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
        si.magFilter = si.minFilter = VK_FILTER_LINEAR;
        si.addressModeU = si.addressModeV = si.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
        check(vkCreateSampler(d, &si, nullptr, &sampler));
        VkDescriptorPoolSize sizes[]{{VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, count},
                                     {VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 4 * count},
                                     {VK_DESCRIPTOR_TYPE_SAMPLER, count},
                                     {VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, 3 * count}};
        VkDescriptorPoolCreateInfo pi{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
        pi.poolSizeCount = 4;
        pi.pPoolSizes = sizes;
        pi.maxSets = count;
        check(vkCreateDescriptorPool(d, &pi, nullptr, &pool));
        VkDescriptorSetLayoutBinding bindings[9]{};
        for (U j = 0; j < 9; ++j)
            bindings[j] = {j,
                           sizes[j == 0   ? 0
                                 : j <= 4 ? 1
                                 : j == 5 ? 2
                                          : 3]
                               .type,
                           1, VK_SHADER_STAGE_COMPUTE_BIT, nullptr};
        VkDescriptorSetLayoutCreateInfo li{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
        li.bindingCount = 9;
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
            VkDescriptorImageInfo infos[9]{};
            VkWriteDescriptorSet writes[9]{};
            for (U j = 0; j < 9; ++j) {
                auto &w = writes[j];
                w.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
                w.dstSet = sets[i];
                w.dstBinding = j;
                w.descriptorCount = 1;
                w.descriptorType = bindings[j].descriptorType;
                if (!j)
                    w.pBufferInfo = &ub;
                else {
                    if (j == 5)
                        infos[j].sampler = sampler;
                    else {
                        U id = j <= 4 ? pass.inputs[j - 1] : pass.output;
                        infos[j].imageView = textures[id].view;
                        infos[j].imageLayout =
                            j <= 4 ? VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL : VK_IMAGE_LAYOUT_GENERAL;
                    }
                    w.pImageInfo = &infos[j];
                }
            }
            vkUpdateDescriptorSets(d, 9, writes, 0, nullptr);
            auto code = read(std::string("shaders/") + pass.name + ".spv");
            VkShaderModuleCreateInfo mi{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
            mi.codeSize = code.size();
            mi.pCode = reinterpret_cast<const U *>(code.data());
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

    void barrier(U i, VkImageLayout before, VkImageLayout after, VkPipelineStageFlags from,
                 VkPipelineStageFlags to, VkAccessFlags src, VkAccessFlags dst) {
        VkImageMemoryBarrier b{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        b.image = textures[i].image;
        b.oldLayout = before;
        b.newLayout = after;
        b.srcAccessMask = src;
        b.dstAccessMask = dst;
        b.subresourceRange = color;
        b.srcQueueFamilyIndex = b.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        vkCmdPipelineBarrier(cmd, from, to, 0, 0, nullptr, 0, nullptr, 1, &b);
    }

    // Both endpoints must be shader-readable. Scratch and outputs are
    // fresh images owned by this queue. Leave the outputs in GENERAL.
    void record(const Plan &p) {
        constexpr auto compute = VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT;
        for (U i = 0; i < p.passes.size(); ++i) {
            const auto &pass = p.passes[i];
            barrier(pass.output, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL,
                    VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, compute, 0, VK_ACCESS_SHADER_WRITE_BIT);
            vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipelines[i]);
            vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, root, 0, 1, &sets[i], 0, nullptr);
            vkCmdDispatch(cmd, pass.x, pass.y, 1);
            if (pass.slot != 2)
                barrier(pass.output, VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, compute,
                        compute, VK_ACCESS_SHADER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT);
        }
    }

    void run(const Plan &p) {
        open(p.adapter);
        images(p);
        prepare(p);
        Bytes result(p.bytes() * (p.n - 1));
        buffer(upload, p.pair.size(), VK_BUFFER_USAGE_TRANSFER_SRC_BIT, p.pair.data());
        buffer(readback, result.size(), VK_BUFFER_USAGE_TRANSFER_DST_BIT);
        VkCommandBufferBeginInfo begin{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        check(vkBeginCommandBuffer(cmd, &begin));
        VkBufferImageCopy region{};
        region.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
        region.imageExtent = {p.w, p.h, 1};
        constexpr auto compute = VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, transfer = VK_PIPELINE_STAGE_TRANSFER_BIT;
        for (U i = 0; i < 2; ++i) {
            region.bufferOffset = i * p.bytes();
            barrier(i, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                    VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, transfer, 0, VK_ACCESS_TRANSFER_WRITE_BIT);
            vkCmdCopyBufferToImage(cmd, upload.handle, textures[i].image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1,
                                   &region);
            barrier(i, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, transfer,
                    compute, VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT);
        }
        record(p);
        for (U i = 0; i < p.n - 1; ++i) {
            region.bufferOffset = i * p.bytes();
            barrier(i + 2, VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, compute, transfer,
                    VK_ACCESS_SHADER_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT);
            vkCmdCopyImageToBuffer(cmd, textures[i + 2].image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                                   readback.handle, 1, &region);
        }
        VkMemoryBarrier done{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        done.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        done.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(cmd, transfer, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &done, 0, nullptr, 0, nullptr);
        check(vkEndCommandBuffer(cmd));
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &cmd;
        check(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
        check(vkQueueWaitIdle(queue));
        void *ptr;
        check(vkMapMemory(d, readback.memory, 0, result.size(), 0, &ptr));
        std::memcpy(result.data(), ptr, result.size());
        vkUnmapMemory(d, readback.memory);
        p.save(result);
    }
};

int main(int argc, char **argv) try {
    Plan p(argc, argv);
    Probe probe;
    probe.run(p);
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
}
