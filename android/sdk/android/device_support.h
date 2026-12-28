#pragma once
#include <vulkan/vulkan.h>

namespace android_fx {
inline bool supportsKernels(VkPhysicalDevice gpu, const VkPhysicalDeviceLimits& l) {
    // detectCut uses a single 16x16 group. Check the dimensions independently.
    if (l.maxComputeWorkGroupInvocations < 256 || l.maxComputeWorkGroupSize[0] < 16 ||
        l.maxComputeWorkGroupSize[1] < 16) return false;
    constexpr auto usage = VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT | VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT |
                           VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT;
    for (VkFormat f : { VK_FORMAT_R16G16_SFLOAT, VK_FORMAT_R16G16B16A16_SFLOAT }) {
        VkFormatProperties props{};
        vkGetPhysicalDeviceFormatProperties(gpu, f, &props);
        if ((props.optimalTilingFeatures & usage) != usage) return false;
    }
    return true;
}
} // namespace android_fx
