#include "scratch.h"
#pragma once
#include "dispatch_graph.h"
#include <vulkan/vulkan.h>
namespace sdr {
constexpr VkFormat vkFormats[]{VK_FORMAT_R8G8B8A8_UNORM,           VK_FORMAT_B8G8R8A8_UNORM,
                               VK_FORMAT_A2B10G10R10_UNORM_PACK32, VK_FORMAT_R16G16B16A16_UNORM,
                               VK_FORMAT_R16G16B16A16_SFLOAT,      VK_FORMAT_R16G16_SFLOAT,
                               VK_FORMAT_R8G8_UNORM};
constexpr VkImageSubresourceRange color{VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
static void check(VkResult result) {
    if (result != VK_SUCCESS) throw std::runtime_error("Vulkan failure " + std::to_string(result));
}

struct Texture {
    VkImage image{};
    bool owned{};
    VkImageView view{};
    VkDeviceMemory memory{};
};
struct Buffer {
    VkBuffer handle{};
    VkDeviceMemory memory{};
};

struct VkResources {
    VkPhysicalDevice gpu{};
    VkDevice d{};
    std::vector<Texture> textures;
    VkCommandBuffer cmd{};
    VkDeviceMemory scratch{};
    uint64_t scratchBytes = 0;

    void releaseImages() {
        for (auto &t : textures) {
            vkDestroyImageView(d, t.view, nullptr);
            if (t.owned) {
                vkDestroyImage(d, t.image, nullptr);
                vkFreeMemory(d, t.memory, nullptr);
            }
        }
        vkFreeMemory(d, scratch, nullptr);
    }
    void allocate(VkMemoryRequirements req, VkMemoryPropertyFlags flags, VkDeviceMemory &mem,
                  VkImage dedicated = VK_NULL_HANDLE) {
        VkPhysicalDeviceMemoryProperties props{};
        vkGetPhysicalDeviceMemoryProperties(gpu, &props);
        for (U i = 0; i < props.memoryTypeCount; ++i) {
            if (!(req.memoryTypeBits & (1u << i)) || (props.memoryTypes[i].propertyFlags & flags) != flags)
                continue;
            VkMemoryAllocateInfo info{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
            VkMemoryDedicatedAllocateInfo dai{VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO};
            dai.image = dedicated;
            if (dedicated) info.pNext = &dai;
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

    void bindScratch(U first, uint64_t available) {
        ScratchLayout plan;
        std::vector<VkMemoryRequirements> req(textures.size());
        std::vector<VkDeviceSize> offsets(textures.size());
        U common = ~0u;
        uint64_t separate = 0;
        for (U i = first; i < textures.size(); ++i) {
            VkImageMemoryRequirementsInfo2 query{VK_STRUCTURE_TYPE_IMAGE_MEMORY_REQUIREMENTS_INFO_2};
            query.image = textures[i].image;
            VkMemoryDedicatedRequirements dedicated{VK_STRUCTURE_TYPE_MEMORY_DEDICATED_REQUIREMENTS};
            VkMemoryRequirements2 out{VK_STRUCTURE_TYPE_MEMORY_REQUIREMENTS_2, &dedicated};
            vkGetImageMemoryRequirements2(d, &query, &out);
            auto &r = req[i] = out.memoryRequirements;
            offsets[i] = plan.append(r.size, r.alignment);
            separate += r.size;
            common &= dedicated.requiresDedicatedAllocation ? 0u : r.memoryTypeBits;
        }
        VkPhysicalDeviceMemoryProperties props{};
        vkGetPhysicalDeviceMemoryProperties(gpu, &props);
        for (U i = 0; i < props.memoryTypeCount; ++i)
            if (!(props.memoryTypes[i].propertyFlags & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT)) common &= ~(1u << i);
        scratchBytes = common ? plan.size : separate;
        checkBudget(scratchBytes, available);
        if (common) allocate({plan.size, 1, common}, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, scratch);
        for (U i = first; i < textures.size(); ++i) {
            auto &t = textures[i];
            if (!common) allocate(req[i], VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, t.memory, t.image);
            check(vkBindImageMemory(d, t.image, common ? scratch : t.memory, common ? offsets[i] : 0));
        }
    }

    void images(const Graph &p, bool host, uint64_t available = UINT64_MAX, bool sparseOutputs = false) {
        textures.resize(host ? p.n + 1 : p.images.size());
        for (U i = 0; i < textures.size(); ++i) {
            const auto im = p.images[i];
            auto &t = textures[i];
            bool input = i < 2, output = !input && i <= p.n;
            // The realtime API owns no output images. Missing outputs are
            // deliberately unbound and their passes will not be dispatched.
            if (sparseOutputs && output && !t.image) continue;
            VkImageCreateInfo ci{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
            ci.imageType = VK_IMAGE_TYPE_2D;
            ci.format = vkFormats[im.format];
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
                (!output && (!(flags & VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT) ||
                             !(flags & VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT))))
                throw std::runtime_error("Missing storage or filtering for format " + std::to_string(ci.format));
            if (!t.image) {
                t.owned = true;
                check(vkCreateImage(d, &ci, nullptr, &t.image));
                if (!host) continue;
                VkMemoryRequirements req;
                vkGetImageMemoryRequirements(d, t.image, &req);
                allocate(req, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, t.memory);
                check(vkBindImageMemory(d, t.image, t.memory, 0));
            }
        }
        if (host) return;
        bindScratch(p.n + 1, available);
        for (U i = 0; i < textures.size(); ++i) {
            auto &t = textures[i];
            if (sparseOutputs && i >= 2 && i <= p.n && !t.image) continue;
            VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
            vi.image = t.image;
            vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
            vi.format = vkFormats[p.images[i].format];
            vi.subresourceRange = color;
            check(vkCreateImageView(d, &vi, nullptr, &t.view));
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
};
} // namespace sdr
