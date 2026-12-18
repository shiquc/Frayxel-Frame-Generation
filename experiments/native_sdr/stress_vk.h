#pragma once
#include "stress.h"
namespace sdr::stress {
struct HostVk {
    Probe &p;
    VkResources scene[4]{};
    VkFence fence{}, pending{};
    bool first = true;
    VkCommandBuffer initial = p.cmd, extra[2]{};
    static constexpr auto compute = VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                          transfer = VK_PIPELINE_STAGE_TRANSFER_BIT;
    ~HostVk() {
        vkDeviceWaitIdle(p.d);
        p.fx.reset();
        for (auto &im : scene)
            im.releaseImages();
        vkDestroyFence(p.d, fence, nullptr);
        vkDestroyFence(p.d, pending, nullptr);
    }
    void begin() {
        if (!first) check(vkResetCommandPool(p.d, p.commands, 0));
        p.cmd = initial;
        VkCommandBufferBeginInfo ci{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        check(vkBeginCommandBuffer(p.cmd, &ci));
        if (!first) return;
        VkFenceCreateInfo fi{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
        check(vkCreateFence(p.d, &fi, nullptr, &fence));
        check(vkCreateFence(p.d, &fi, nullptr, &pending));
        std::vector<U> pixels;
        for (U k = 0; k < 4; ++k) {
            auto sc = scenes[k];
            auto &im = scene[k];
            im.gpu = p.gpu;
            im.d = p.d;
            im.cmd = p.cmd;
            im.images(Graph(sc.w, sc.h, sc.fmt, 4, nullptr), true);
            for (U i = 0; i < 2; ++i)
                for (U y = 0; y < sc.h; ++y)
                    for (U x = 0; x < sc.w; ++x)
                        pixels.push_back(sc.pixel(i, x, y));
        }
        p.buffer(p.upload, pixels.size() * sizeof(U), VK_BUFFER_USAGE_TRANSFER_SRC_BIT, pixels.data());
        p.buffer(p.readback, total, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
        VkBufferImageCopy copy{};
        copy.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
        for (U k = 0; k < 4; ++k) {
            auto sc = scenes[k];
            auto &im = scene[k];
            copy.imageExtent = {sc.w, sc.h, 1};
            for (U i = 0; i < 2; ++i) {
                im.barrier(i, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                           VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, transfer, 0, VK_ACCESS_TRANSFER_WRITE_BIT);
                vkCmdCopyBufferToImage(p.cmd, p.upload.handle, im.textures[i].image,
                                       VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &copy);
                im.barrier(i, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                           transfer, compute, VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT);
                copy.bufferOffset += sc.w * sc.h * sizeof(U);
            }
            for (U i = 2; i < 5; ++i)
                im.barrier(i, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL,
                           VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, compute, 0, VK_ACCESS_SHADER_WRITE_BIT);
        }
        auto &t = scene[0].textures;
        VkImage out[]{t[2].image, t[3].image, t[4].image};
        p.fx.reset(fxCreateBudgetedVulkan(p.gpu, p.d, scenes[0].w, scenes[0].h, vkFormats[scenes[0].fmt],
                                          t[0].image, t[1].image, 4, out, 3, nullptr, 1));
        require(!p.fx, "Underfunded create accepted");
        p.fx.reset(fxCreateBudgetedVulkan(p.gpu, p.d, scenes[0].w, scenes[0].h, vkFormats[scenes[0].fmt],
                                          t[0].image, t[1].image, 4, out, 3, nullptr, budget));
        require(bool(p.fx), fxErrorVulkan());
        require(fxRecordSlotVulkan(p.fx.get(), 3, p.cmd) == -1, "Bad slot accepted");
    }
    uint64_t bytes() const { return fxScratchBytesVulkan(p.fx.get()); }
    void record(Job j) {
        auto &im = scene[j.scene];
        im.cmd = p.cmd;
        auto &t = im.textures;
        auto sc = scenes[j.scene];
        VkImage out[]{t[j.dest(0)].image, t[j.dest(1)].image, t[j.dest(2)].image};
        auto bind = [&](VkFence f) {
            return fxBindVulkan(p.fx.get(), j.slot, sc.w, sc.h, vkFormats[sc.fmt], t[j.a()].image, t[j.b()].image,
                                out, 3, f);
        };
        if (j.timed([&] { return bind(first ? VK_NULL_HANDLE : fence); }))
            throw std::runtime_error(fxErrorVulkan());
        if (first) {
            if (j.slot == 0) {
                auto live = bytes();
                require(live && !fxSetScratchLimitVulkan(p.fx.get(), live), "Exact budget rejected");
                require(fxSetScratchLimitVulkan(p.fx.get(), live - 1) == -1, "Invalid budget accepted");
                U alt = (j.scene + 1) % 4;
                auto &other = scene[alt].textures;
                VkImage dst[]{other[2].image, other[3].image, other[4].image};
                int rc = fxBindVulkan(p.fx.get(), 0, scenes[alt].w, scenes[alt].h, vkFormats[scenes[alt].fmt],
                                      other[0].image, other[1].image, dst, 3, VK_NULL_HANDLE);
                require(rc == -1 && bytes() == live, "Over-budget rebind changed slot");
                require(!fxSetScratchLimitVulkan(p.fx.get(), budget), "Budget restore failed");
            }
            auto saved = out[1];
            out[1] = out[0];
            require(bind(VK_NULL_HANDLE) == -1, "Aliased outputs accepted");
            out[1] = saved;
        }
        if (fxRecordSlotVulkan(p.fx.get(), j.slot, p.cmd)) throw std::runtime_error(fxErrorVulkan());
        require(bind(pending) == 1 && fxReleaseSlotVulkan(p.fx.get(), j.slot, pending) == 1,
                "Pending slot modified");
        if (first) require(bind(VK_NULL_HANDLE) == -1, "Missing fence accepted");
        for (U i = 0; i < 3; ++i) {
            VkBufferImageCopy copy{};
            copy.bufferOffset = j.offset(i);
            copy.bufferRowLength = stride / sizeof(U);
            copy.imageOffset = {int(sc.w / 2), int(sc.h / 2), 0};
            copy.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
            copy.imageExtent = {side, side, 1};
            im.barrier(j.dest(i), VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, compute,
                       transfer, VK_ACCESS_SHADER_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT);
            vkCmdCopyImageToBuffer(p.cmd, out[i], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, p.readback.handle, 1,
                                   &copy);
            im.barrier(j.dest(i), VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, VK_IMAGE_LAYOUT_GENERAL, transfer,
                       compute, VK_ACCESS_TRANSFER_READ_BIT, VK_ACCESS_SHADER_WRITE_BIT);
        }
    }
    void advance(U index) {
        if (!extra[0]) {
            VkCommandBufferAllocateInfo ai{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
            ai.commandPool = p.commands;
            ai.commandBufferCount = 2;
            check(vkAllocateCommandBuffers(p.d, &ai, extra));
        }
        check(vkEndCommandBuffer(p.cmd));
        VkSubmitInfo info{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        info.commandBufferCount = 1;
        info.pCommandBuffers = &p.cmd;
        check(vkQueueSubmit(p.queue, 1, &info, VK_NULL_HANDLE));
        p.cmd = extra[index];
        VkCommandBufferBeginInfo beginInfo{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        check(vkBeginCommandBuffer(p.cmd, &beginInfo));
    }
    const uint8_t *submit() {
        VkMemoryBarrier done{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        done.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        done.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(p.cmd, transfer, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &done, 0, nullptr, 0, nullptr);
        check(vkEndCommandBuffer(p.cmd));
        VkSubmitInfo info{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        info.commandBufferCount = 1;
        info.pCommandBuffers = &p.cmd;
        if (!first) check(vkResetFences(p.d, 1, &fence));
        first = false;
        check(vkQueueSubmit(p.queue, 1, &info, fence));
        check(vkWaitForFences(p.d, 1, &fence, VK_TRUE, 30000000000ull));
        void *ptr;
        check(vkMapMemory(p.d, p.readback.memory, 0, total, 0, &ptr));
        return static_cast<const uint8_t *>(ptr);
    }
    void unmap() { vkUnmapMemory(p.d, p.readback.memory); }
    void release() {
        begin();
        for (U s = 0; s < 3; ++s) {
            require(!fxReleaseSlotVulkan(p.fx.get(), s, fence), "Release failed");
            require(fxRecordSlotVulkan(p.fx.get(), s, p.cmd) == -1, "Released slot recorded");
        }
        check(vkEndCommandBuffer(p.cmd));
    }
};
inline void test(Probe &p, Options config) {
    VkPhysicalDeviceIDProperties ids{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ID_PROPERTIES};
    VkPhysicalDeviceProperties2 props{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, &ids};
    vkGetPhysicalDeviceProperties2(p.gpu, &props);
    LUID luid{};
    std::memcpy(&luid, ids.deviceLUID, sizeof(luid));
    HostVk host{p};
    run(host, config, ids.deviceLUIDValid ? &luid : nullptr);
}
} // namespace sdr::stress
