#include "plan.h"
#include "frayxel_vk.h"
#include "vk_resources.h"
#include <filesystem>
#include <memory>
#include <type_traits>
#include <windows.h>
using namespace sdr;

struct Probe : VkResources {
    VkInstance instance{};
    VkQueue queue{};
    VkQueryPool queries{};
    VkFence complete{};
    U validBits{};
    double period{};
    VkCommandPool commands{};
    Buffer upload{}, readback{};
    std::unique_ptr<FxVulkan, decltype(&fxDestroyVulkan)> fx{nullptr, fxDestroyVulkan};
    ~Probe() {
        if (d) {
            vkDeviceWaitIdle(d);
            vkDestroyCommandPool(d, commands, nullptr);
            vkDestroyQueryPool(d, queries, nullptr);
            vkDestroyFence(d, complete, nullptr);
            fx.reset();
            releaseImages();
            for (auto b : {upload, readback}) {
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
        validBits = families[family].timestampValidBits;
        period = props.limits.timestampPeriod;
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

    void run(const Plan &p, bool rebind, const char *compare) {
        open(p.adapter);
        Graph graph(p.w, p.h, p.input, p.n, p.model ? p.weights.data() : nullptr);
        images(graph, true);
        VkImage outputs[FX_MAX_OUTPUTS]{};
        for (U i = 0; i < p.n - 1; ++i)
            outputs[i] = textures[i + 2].image;
        if (fxCreateVulkan(gpu, d, p.w, p.h, vkFormats[p.input], textures[0].image, textures[1].image, p.n,
                           outputs, 0, nullptr) ||
            !fxRecordVulkan(nullptr, cmd))
            throw std::runtime_error("Invalid Vulkan arguments accepted");
        fx.reset(fxCreateVulkanEx(gpu, d, p.w, p.h, vkFormats[p.input], textures[0].image, textures[1].image, p.n,
                                outputs, p.n - 1, p.model ? p.weights.data() : nullptr, 0, p.color));
        if (!fx) throw std::runtime_error(fxErrorVulkan());
        // Use the same device, queue, inputs and outputs for both versions.
        std::unique_ptr<std::remove_pointer_t<HMODULE>, decltype(&FreeLibrary)> module(nullptr, FreeLibrary);
        decltype(fx) baseline(nullptr, fxDestroyVulkan);
        decltype(&fxRecordVulkan) recordBase = nullptr;
        if (compare) {
            auto path = std::filesystem::absolute(compare);
            auto current = GetModuleHandleW(L"frayxel_vk.dll");
            module.reset(LoadLibraryExW(path.c_str(), nullptr, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR |
                                                               LOAD_LIBRARY_SEARCH_SYSTEM32));
            if (!module || module.get() == current)
                throw std::runtime_error("Expected a separate Vulkan baseline DLL");
            auto create = reinterpret_cast<decltype(&fxCreateVulkan)>(GetProcAddress(module.get(), "fxCreateVulkan"));
            auto destroy = reinterpret_cast<decltype(&fxDestroyVulkan)>(GetProcAddress(module.get(), "fxDestroyVulkan"));
            recordBase = reinterpret_cast<decltype(recordBase)>(GetProcAddress(module.get(), "fxRecordVulkan"));
            if (!create || !destroy || !recordBase) throw std::runtime_error("Missing Vulkan baseline entry points");
            baseline = decltype(fx)(create(gpu, d, p.w, p.h, vkFormats[p.input], textures[0].image,
                                           textures[1].image, p.n, outputs, p.n - 1,
                                           p.model ? p.weights.data() : nullptr), destroy);
            if (!baseline) throw std::runtime_error("Baseline context creation failed");
        }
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
            region.bufferOffset = p.bench ? 0 : i * p.bytes();
            barrier(i, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                    VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, transfer, 0, VK_ACCESS_TRANSFER_WRITE_BIT);
            vkCmdCopyBufferToImage(cmd, upload.handle, textures[i].image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1,
                                   &region);
            barrier(i, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, transfer,
                    compute, VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT);
        }
        for (U i = 2; i <= p.n; ++i)
            barrier(i, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                    compute, 0, VK_ACCESS_SHADER_WRITE_BIT);
        auto record = [&] {
            if (fxRecordVulkan(fx.get(), cmd)) throw std::runtime_error(fxErrorVulkan());
        };
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &cmd;
        if (rebind) {
            auto bind = [&](U second) {
                std::reverse(outputs, outputs + p.n - 1);
                if (fxBindVulkan(fx.get(), 0, p.w, p.h, vkFormats[p.input], textures[0].image,
                                 textures[second].image, outputs, p.n - 1, complete))
                    throw std::runtime_error(fxErrorVulkan());
            };
            bind(0);
            record();
            check(vkEndCommandBuffer(cmd));
            VkFenceCreateInfo ci{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
            check(vkCreateFence(d, &ci, nullptr, &complete));
            check(vkQueueSubmit(queue, 1, &submit, complete));
            check(vkWaitForFences(d, 1, &complete, VK_TRUE, 30000000000ull));
            check(vkResetCommandPool(d, commands, 0));
            bind(1);
            check(vkBeginCommandBuffer(cmd, &begin));
            VkMemoryBarrier order{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
            order.srcAccessMask = order.dstAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
            vkCmdPipelineBarrier(cmd, compute, compute, 0, 1, &order, 0, nullptr, 0, nullptr);
        }
        constexpr U count = Plan::batches + 1;
        if (p.bench) {
            if (!validBits) throw std::runtime_error("Queue lacks timestamps");
            record();
            barrier(1, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, compute,
                    transfer, VK_ACCESS_SHADER_READ_BIT, VK_ACCESS_TRANSFER_WRITE_BIT);
            region.bufferOffset = p.bytes();
            vkCmdCopyBufferToImage(cmd, upload.handle, textures[1].image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1,
                                   &region);
            barrier(1, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, transfer,
                    compute, VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT);
            VkQueryPoolCreateInfo q{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
            q.queryType = VK_QUERY_TYPE_TIMESTAMP;
            q.queryCount = count;
            check(vkCreateQueryPool(d, &q, nullptr, &queries));
            vkCmdResetQueryPool(cmd, queries, 0, count);
            vkCmdWriteTimestamp(cmd, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, queries, 0);
            for (U i = 0; i < Plan::batches; ++i) {
                VkMemoryBarrier order{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
                order.srcAccessMask = order.dstAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
                vkCmdPipelineBarrier(cmd, compute, compute, 0, 1, &order, 0, nullptr, 0, nullptr);
                // Match the D3D12 probe. The last output belongs to the current DLL.
                if (baseline && (i % 4 == 1 || i % 4 == 2)) {
                    if (recordBase(baseline.get(), cmd)) throw std::runtime_error("Baseline recording failed");
                } else {
                    record();
                }
                vkCmdWriteTimestamp(cmd, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, queries, i + 1);
            }
        } else
            record();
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
        check(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
        check(vkQueueWaitIdle(queue));
        if (p.bench) {
            uint64_t times[count]{};
            check(vkGetQueryPoolResults(d, queries, 0, count, sizeof(times), times, sizeof(uint64_t),
                                        VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT));
            p.times(times, period / 1e6, ~uint64_t(0) >> (64 - validBits));
        }
        void *ptr;
        check(vkMapMemory(d, readback.memory, 0, result.size(), 0, &ptr));
        std::memcpy(result.data(), ptr, result.size());
        vkUnmapMemory(d, readback.memory);
        p.save(result);
    }
};

#include "stress_vk.h"

int main(int argc, char **argv) try {
    Probe probe;
    if (argc == 4 && std::string(argv[2]) == "--stress") {
        probe.open(std::stoul(argv[1]));
        stress::test(probe, stress::options(argv[3]));
        return 0;
    }
    bool rebind = argc == 9 && std::string(argv[8]) == "--rebind";
    const bool compare = argc == 10 && std::string(argv[8]) == "--bench";
    Plan p(argc - int(rebind) - int(compare), argv);
    probe.run(p, rebind, compare ? argv[9] : nullptr);
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
}
