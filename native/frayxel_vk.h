#pragma once
#include "frayxel.h"
#include <vulkan/vulkan.h>
#ifdef FXVK_BUILD
#define FXVK_API __declspec(dllexport)
#else
#define FXVK_API __declspec(dllimport)
#endif

#ifdef __cplusplus
extern "C" {
#endif
enum { FXVK_SLOT_COUNT = 3 };
typedef struct FxVulkan FxVulkan;
// Vulkan 1.1+, enable shaderStorageImageWriteWithoutFormat on the logical
// device. Ordinary 2D, single mip/layer/sample, optimal tiling, same device.
// Both inputs sampled. Outputs storage, distinct and disjoint from inputs.
// RGBA8, A2B10G10R10_PACK32, RGBA16 UNORM or RGBA16_SFLOAT. BGRA8 input
// requires RGBA8 output. The host guarantees the declared image metadata.
// Two to six times. Supply multiplier-1 outputs. Optional 121 weights for 2x.
// The device must outlive the context. Keep images alive while bound.
// Creates views for the initial binding in slot 0.
FXVK_API FxVulkan* fxCreateVulkan(VkPhysicalDevice physical, VkDevice device,
                                 unsigned width, unsigned height, VkFormat inputFormat,
                                 VkImage a, VkImage b, unsigned multiplier, const VkImage* outputs,
                                 unsigned outputCount, const float* weights);
// Limit only device memory allocated for internal scratch images, including
// alignment, all live slots and transient replacement storage. Zero = unlimited.
// The original creator uses zero. Reject over-budget binds without evicting
// any slot. Lowering the cap below current usage fails and keeps the old cap.
FXVK_API FxVulkan* fxCreateBudgetedVulkan(VkPhysicalDevice physical, VkDevice device,
                                 unsigned width, unsigned height, VkFormat inputFormat,
                                 VkImage a, VkImage b, unsigned multiplier, const VkImage* outputs,
                                 unsigned outputCount, const float* weights, uint64_t limitBytes);
// Explicit FX_COLOR_* encoding. HDR requires null weights and matching textures.
FXVK_API FxVulkan* fxCreateVulkanEx(VkPhysicalDevice physical, VkDevice device,
                                 unsigned width, unsigned height, VkFormat inputFormat,
                                 VkImage a, VkImage b, unsigned multiplier, const VkImage* outputs,
                                 unsigned outputCount, const float* weights, uint64_t limitBytes, unsigned color);
FXVK_API int fxSetScratchLimitVulkan(FxVulkan* context, uint64_t limitBytes);
// Current scratch bytes, or zero for a null context.
FXVK_API uint64_t fxScratchBytesVulkan(const FxVulkan* context);

// Record outside render passes on one compute-capable queue. Caller manages
// ownership, external hazards and layouts: inputs SHADER_READ_ONLY_OPTIMAL,
// outputs GENERAL, unchanged on return. Rebind compute state afterwards.
FXVK_API int fxRecordVulkan(FxVulkan* context, VkCommandBuffer commands);
// Slots 0..2 use separate scratch, views and descriptor sets. The original
// record function uses 0. Bind retains the context multiplier and weights.
// After recording, bind/release requires the fence covering the slot's last
// submission, BEFORE resetting it. Never replay a previously recorded buffer
// after a successful rebind/release. Unused slots allow VK_NULL_HANDLE.
// Returns 0 on success, 1 if pending, -1 on error. Failed calls leave bindings
// intact. No implicit synchronization. Serialize host calls on one queue.
FXVK_API int fxBindVulkan(FxVulkan* context, unsigned slot, unsigned width, unsigned height,
                         VkFormat inputFormat, VkImage a, VkImage b, const VkImage* outputs,
                         unsigned outputCount, VkFence fence);
FXVK_API int fxRecordSlotVulkan(FxVulkan* context, unsigned slot, VkCommandBuffer commands);
FXVK_API int fxReleaseSlotVulkan(FxVulkan* context, unsigned slot, VkFence fence);
// Destroy after all uses finish. No implicit submission or device wait.
FXVK_API void fxDestroyVulkan(FxVulkan* context);
FXVK_API const char* fxErrorVulkan(void);
#ifdef __cplusplus
}
#endif
