#pragma once
#include <vulkan/vulkan.h>
#ifdef FXVK_BUILD
#define FXVK_API __declspec(dllexport)
#else
#define FXVK_API __declspec(dllimport)
#endif

#ifdef __cplusplus
extern "C" {
#endif
typedef struct FxVulkan FxVulkan;
// Vulkan 1.1+, enable shaderStorageImageWriteWithoutFormat on the logical
// device. Ordinary 2D, single mip/layer/sample, optimal tiling, same device.
// Both inputs sampled. Outputs storage, distinct and disjoint from inputs.
// RGBA8, A2B10G10R10_PACK32, RGBA16 UNORM or RGBA16_SFLOAT. BGRA8 input
// requires RGBA8 output. The host guarantees the declared image metadata.
// Two to four times. Supply multiplier-1 outputs. Optional 121 weights for 2x.
// Borrowed images and device must outlive the context. Views are created here.
FXVK_API FxVulkan* fxCreateVulkan(VkPhysicalDevice physical, VkDevice device,
                                 unsigned width, unsigned height, VkFormat inputFormat,
                                 VkImage a, VkImage b, unsigned multiplier, const VkImage* outputs,
                                 unsigned outputCount, const float* weights);
// Record outside render passes on one compute-capable queue. Caller manages
// ownership, external hazards and layouts: inputs SHADER_READ_ONLY_OPTIMAL,
// outputs GENERAL, unchanged on return. Rebind compute state afterwards.
FXVK_API int fxRecordVulkan(FxVulkan* context, VkCommandBuffer commands);
// Destroy after all uses finish. No implicit submission or device wait.
FXVK_API void fxDestroyVulkan(FxVulkan* context);
FXVK_API const char* fxErrorVulkan(void);
#ifdef __cplusplus
}
#endif
