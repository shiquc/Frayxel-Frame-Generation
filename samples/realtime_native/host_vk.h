#pragma once
#include <frayxel_rt_vk.h>
using Api = FxRtApiVk;
using Stream = FxRtStreamVk;
using Input = FxRtInputVk;
using GetApi = FxRtGetApiVkFn;
constexpr auto dllName = L"frayxel_vk.dll";
constexpr auto symbol = "fxGetRealtimeApiVulkan";
using RecordPhases = FxRtRecordPhasesVkFn;
constexpr auto phaseSymbol = "fxRecordPhasesVulkan";
#ifndef FRAYXEL_DYNAMIC
constexpr auto directPhases = &fxRecordPhasesVulkan;
constexpr auto direct = &fxGetRealtimeApiVulkan;
#endif
static void check(VkResult r) {
    if (r != VK_SUCCESS) throw std::runtime_error("Vulkan failure " + std::to_string(r));
}
struct Host {
    VkInstance instance{};
    VkPhysicalDevice gpu{};
    VkDevice d{};
    VkQueue queue{};
    VkCommandPool commands{};
    VkCommandBuffer cmd{};
    VkFence fence[3]{};
    U family = 0, w = 0, h = 0, active = 0;
    VkFormat format{};
    U bpp = 4;
    static constexpr auto unorm16 = VK_FORMAT_R16G16B16A16_UNORM;
    static constexpr auto float16 = VK_FORMAT_R16G16B16A16_SFLOAT;
    VkImage image[2 + FX_MAX_OUTPUTS]{};
    VkDeviceMemory memory[2 + FX_MAX_OUTPUTS]{}, staging{};
    VkBuffer upload{};
    static constexpr auto rgba = VK_FORMAT_R8G8B8A8_UNORM;
    static constexpr auto rgb10 = VK_FORMAT_A2B10G10R10_UNORM_PACK32;
    static constexpr auto bgra = VK_FORMAT_B8G8R8A8_UNORM;
    static constexpr auto compute = VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT;
    static constexpr auto transfer = VK_PIPELINE_STAGE_TRANSFER_BIT;
    static constexpr auto read = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
    void release() {
        for (U i = 0; i < 2 + FX_MAX_OUTPUTS; ++i) {
            vkDestroyImage(d, image[i], nullptr);
            vkFreeMemory(d, memory[i], nullptr);
            image[i] = {};
            memory[i] = {};
        }
        vkDestroyBuffer(d, upload, nullptr);
        vkFreeMemory(d, staging, nullptr);
        upload = {};
        staging = {};
    }
    ~Host() {
        if (d) {
            vkDeviceWaitIdle(d);
            release();
            for (auto f : fence)
                vkDestroyFence(d, f, nullptr);
            vkDestroyCommandPool(d, commands, nullptr);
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
        if (props.apiVersion < VK_API_VERSION_1_1 || 512 % props.limits.minUniformBufferOffsetAlignment)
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
        family = 0;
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
        VkFenceCreateInfo fi{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
        for (auto &f : fence)
            check(vkCreateFence(d, &fi, nullptr, &f));
    }

    VkDeviceMemory allocate(VkMemoryRequirements req, VkMemoryPropertyFlags flags) {
        VkPhysicalDeviceMemoryProperties props{};
        vkGetPhysicalDeviceMemoryProperties(gpu, &props);
        for (U i = 0; i < props.memoryTypeCount; ++i) {
            if (!(req.memoryTypeBits & (1u << i)) || (props.memoryTypes[i].propertyFlags & flags) != flags)
                continue;
            VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
            ai.allocationSize = req.size;
            ai.memoryTypeIndex = i;
            VkDeviceMemory mem{};
            check(vkAllocateMemory(d, &ai, nullptr, &mem));
            return mem;
        }
        throw std::runtime_error("No compatible Vulkan memory");
    }
    void buffer(VkBuffer &b, VkDeviceMemory &mem, U bytes, VkBufferUsageFlags usage) {
        VkBufferCreateInfo ci{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        ci.size = bytes;
        ci.usage = usage;
        check(vkCreateBuffer(d, &ci, nullptr, &b));
        VkMemoryRequirements req{};
        vkGetBufferMemoryRequirements(d, b, &req);
        mem = allocate(req, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        check(vkBindBufferMemory(d, b, mem, 0));
    }
    void barrier(U i, VkImageLayout before, VkImageLayout after, VkPipelineStageFlags from,
                 VkPipelineStageFlags to, VkAccessFlags src, VkAccessFlags dst) {
        VkImageMemoryBarrier b{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        b.image = image[i];
        b.oldLayout = before;
        b.newLayout = after;
        b.srcAccessMask = src;
        b.dstAccessMask = dst;
        b.srcQueueFamilyIndex = b.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        b.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
        vkCmdPipelineBarrier(cmd, from, to, 0, 0, nullptr, 0, nullptr, 1, &b);
    }
    void resize(U width, U height, VkFormat fmt, bool bgraOutput = false) {
        release();
        w = width;
        h = height;
        format = fmt;
        bpp = fmt == unorm16 || fmt == float16 ? 8 : 4;
        buffer(upload, staging, w * h * bpp * 2, VK_BUFFER_USAGE_TRANSFER_SRC_BIT);
        for (U i = 0; i < 2 + FX_MAX_OUTPUTS; ++i) {
            VkImageCreateInfo ci{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
            ci.imageType = VK_IMAGE_TYPE_2D;
            ci.format = i >= 2 && fmt == bgra && !bgraOutput ? rgba : fmt;
            ci.extent = {w, h, 1};
            ci.mipLevels = ci.arrayLayers = 1;
            ci.samples = VK_SAMPLE_COUNT_1_BIT;
            ci.usage = VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
                       (i < 2 ? VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT
                              : VK_IMAGE_USAGE_STORAGE_BIT);
            check(vkCreateImage(d, &ci, nullptr, &image[i]));
            VkMemoryRequirements req{};
            vkGetImageMemoryRequirements(d, image[i], &req);
            memory[i] = allocate(req, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
            check(vkBindImageMemory(d, image[i], memory[i], 0));
        }
    }
    int caps(Api &api, FxRtCaps *out) { return api.getCaps(gpu, d, family, out); }
    int create(Api &api, FxRtConfig &c, Stream **out, uint64_t limit = 0) {
        return api.create(gpu, d, family, &c, limit, out);
    }
    void begin() {
        check(vkResetCommandPool(d, commands, 0));
        VkCommandBufferBeginInfo ci{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        check(vkBeginCommandBuffer(cmd, &ci));
        for (U i = 2; i < 2 + FX_MAX_OUTPUTS; ++i)
            barrier(i, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                    compute, 0, VK_ACCESS_SHADER_WRITE_BIT);
    }
    void fill(U id, U i = 0, decltype(&fillRow) writeRow = fillRow) {
        void *ptr;
        check(vkMapMemory(d, staging, 0, VK_WHOLE_SIZE, 0, &ptr));
        for (U y = 0; y < h; ++y)
            writeRow(static_cast<U *>(ptr) + (i * h + y) * w * bpp / 4, w, y, id, bpp, format == float16);
        vkUnmapMemory(d, staging);
        VkBufferImageCopy region{};
        region.bufferOffset = i * w * h * bpp;
        region.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
        region.imageExtent = {w, h, 1};
        barrier(i, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, transfer, 0, VK_ACCESS_TRANSFER_WRITE_BIT);
        vkCmdCopyBufferToImage(cmd, upload, image[i], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &region);
        barrier(i, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, read, transfer, compute, VK_ACCESS_TRANSFER_WRITE_BIT,
                VK_ACCESS_SHADER_READ_BIT);
    }
    Input input(U id, U rate, U mask) {
        Input in{sizeof(in), 0, rate, mask, id, id};
        in.commands = cmd;
        in.current = image[0];
        in.width = w;
        in.height = h;
        in.format = format;
        for (U j = 0; j < FX_MAX_OUTPUTS; ++j)
            if (mask & (1u << j)) in.outputs[j] = image[j + 2];
        return in;
    }
    void discard() { check(vkEndCommandBuffer(cmd)); }
    void submit(U slot = 0) {
        check(vkEndCommandBuffer(cmd));
        VkSubmitInfo info{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        info.commandBufferCount = 1;
        info.pCommandBuffers = &cmd;
        active = slot;
        check(vkResetFences(d, 1, &fence[slot]));
        check(vkQueueSubmit(queue, 1, &info, fence[slot]));
    }
    int commit(Api &api, Stream *s, U slot) { return api.submitted(s, slot, fence[active]); }
    void wait() { check(vkWaitForFences(d, 1, &fence[active], VK_TRUE, 30000000000ull)); }
};
