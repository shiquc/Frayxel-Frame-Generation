#pragma once
#include "frayxel_vk.h"
#include "frayxel_rt.h"

#ifdef __cplusplus
extern "C" {
#endif
typedef struct FxRtStreamVk FxRtStreamVk;
// Serialize calls. Use one ordered compute-capable queue, outside render passes.
// Vulkan 1.1, shaderStorageImageWriteWithoutFormat enabled. Host guarantees
// same-device, single-mip/layer/sample optimal images and queue ownership.
// Current: SAMPLED | TRANSFER_SRC, SHADER_READ_ONLY_OPTIMAL. Outputs: STORAGE,
// GENERAL. Host manages external dependencies. Layouts restored on return.
// BGRA8 requires RGBA8 output unless the stream was created with
// FXRT_BGRA_OUTPUT (see FXRT_CAP_BGRA_OUTPUT); then outputs match the input.
// Other SDR formats match. Rebind compute state.
typedef struct FxRtInputVk {
    uint32_t structSize, flags, multiplier, outputMask;
    uint64_t frameId, timestampNs;
    uint32_t slot; // 0..2, must have retired before reuse
    uint32_t width, height;
    VkFormat format;
    VkCommandBuffer commands;
    VkImage current;
    VkImage outputs[FX_MAX_OUTPUTS]; // null iff bit i is clear, time (i+1)/multiplier
} FxRtInputVk;

typedef struct FxRtApiVk {
    uint32_t structSize, abiVersion;
    int32_t (*getCaps)(VkPhysicalDevice, VkDevice, uint32_t queueFamily, FxRtCaps *);
    // FLOW only. Budget covers live scratch + history images, zero = unlimited.
    int32_t (*create)(VkPhysicalDevice, VkDevice, uint32_t queueFamily, const FxRtConfig *,
                      uint64_t imageBudgetBytes, FxRtStreamVk **);
    int32_t (*queryFormat)(FxRtStreamVk *, uint32_t format, uint32_t *flags);
    // OK/WARMUP/HISTORY_ONLY stage one frame. NOT_READY records nothing.
    int32_t (*record)(FxRtStreamVk *, const FxRtInputVk *, FxRtResult *);
    // Call after queue submission with a completion fence covering the work.
    int32_t (*submitted)(FxRtStreamVk *, uint32_t slot, VkFence);
    // Only for discarded, never submitted commands. Never replay a recording.
    int32_t (*cancel)(FxRtStreamVk *, uint32_t slot);
    // Nonblocking. Keep fence and resources alive until OK, then reset fence.
    int32_t (*retire)(FxRtStreamVk *, uint32_t slot);
    int32_t (*reset)(FxRtStreamVk *);
    void (*destroy)(FxRtStreamVk *); // only after GPU completion
    const char *(*lastError)(void);
    int32_t (*pollTiming)(FxRtStreamVk *, FxRtTiming *); // available after retire
    uint64_t (*imageBytes)(FxRtStreamVk *);
} FxRtApiVk;

typedef int32_t (*FxRtGetApiVkFn)(uint32_t requestedAbi, FxRtApiVk *api);
// Optional standalone export. Check FXRT_CAP_PHASES and resolve from the stream's shared object.
typedef int32_t (*FxRtRecordPhasesVkFn)(FxRtStreamVk *stream, const FxRtInputVk *input,
    const FxRtPhases *phases, FxRtResult *result);
FXVK_API int32_t fxRecordPhasesVulkan(FxRtStreamVk *stream, const FxRtInputVk *input,
    const FxRtPhases *phases, FxRtResult *result);

// Check FXRT_CAP_CACHED_FLOW. See the split FLOW contract in frayxel_rt.h.
typedef int32_t (*FxRtRecordFlowVkFn)(FxRtStreamVk*, const FxRtInputVk*, FxRtResult*);
FXVK_API int32_t fxRecordFlowVulkan(FxRtStreamVk*, const FxRtInputVk*, FxRtResult*);
typedef int32_t (*FxRtRecordComposeVkFn)(FxRtStreamVk*, const FxRtInputVk*, const FxRtPhases*, FxRtResult*);
FXVK_API int32_t fxRecordComposeVulkan(FxRtStreamVk*, const FxRtInputVk*, const FxRtPhases*, FxRtResult*);

FXVK_API int32_t fxGetRealtimeApiVulkan(uint32_t requestedAbi, FxRtApiVk *api);
#ifdef __cplusplus
}
#endif
