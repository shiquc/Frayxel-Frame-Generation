#pragma once
#include <stdint.h>
#include <d3d11.h>
#include "frayxel.h"

#ifdef __cplusplus
extern "C" {
#endif

// Windows x64. Zero-initialize every structure and set structSize to sizeof it.
// One stream per source. Serialize calls on the immediate-context owner thread.
#define FXRT_ABI_V1 0x00010000u
typedef struct FxRtStream11 FxRtStream11;
enum {
    FXRT_OK = 0, FXRT_WARMUP = 1, FXRT_HISTORY_ONLY = 2, FXRT_NOT_READY = 3,
    FXRT_INVALID = -1, FXRT_UNSUPPORTED = -2, FXRT_DEVICE_LOST = -3,
    FXRT_FAILED = -4, FXRT_ABI_MISMATCH = -5
};
enum { FXRT_FLOW = 0, FXRT_MODEL_2X = 1 };
enum { FXRT_STANDARD = 0, FXRT_PERFORMANCE = 1 };
enum { FXRT_RESET_BEFORE = 1u };
enum { FXRT_CAP_FLOW = 1u, FXRT_CAP_MODEL_2X = 2u, FXRT_CAP_SELECT = 4u, FXRT_CAP_TIMING = 8u };
enum { FXRT_HALF_FLOW = 1u, FXRT_WIDE_MOTION = 2u, FXRT_PIXEL_ART = 4u, FXRT_TIMING = 8u };

typedef struct FxRtConfig11 {
    uint32_t structSize, algorithm, shaderVariant, weightCount;
    const float* weights; // copied at create, 121 for MODEL_2X, otherwise NULL
    uint32_t options, lumaMode; // FXRT_* option bits and FX_LUMA_* from frayxel.h
} FxRtConfig11;

typedef struct FxRtCaps11 {
    uint32_t structSize, flags, maxFlowMultiplier, maxModelMultiplier;
} FxRtCaps11;

typedef struct FxRtInput11 {
    uint32_t structSize, flags, multiplier, outputMask;
    uint64_t frameId, timestampNs; // timestamp 0 disables continuity check
    ID3D11ShaderResourceView* current;
    // Bit i selects (i+1)/multiplier. Unused slots MUST be NULL.
    // Zero mask still snapshots current for the next pair.
    ID3D11UnorderedAccessView* outputs[3];
} FxRtInput11;

typedef struct FxRtResult11 {
    uint32_t structSize, validMask; // submitted slots, not a completion fence
    uint64_t previousId, currentId;
} FxRtResult11;

typedef struct FxRtTiming11 {
    uint32_t structSize, validMask;
    uint64_t previousId, currentId;
    double flowMs, fusionMs;
} FxRtTiming11;

typedef struct FxRtApi11 {
    uint32_t structSize, abiVersion;
    int32_t (*getCaps)(ID3D11Device*, FxRtCaps11*);
    int32_t (*create)(ID3D11Device*, const FxRtConfig11*, FxRtStream11**);
    int32_t (*queryFormat)(FxRtStream11*, uint32_t format, uint32_t* flags);
    int32_t (*submit)(FxRtStream11*, const FxRtInput11*, FxRtResult11*);
    void (*reset)(FxRtStream11*);
    void (*destroy)(FxRtStream11*);
    const char* (*lastError)(void);
    // Optional GPU measurements, oldest first. Never waits or flushes.
    int32_t (*pollTiming)(FxRtStream11*, FxRtTiming11*);
} FxRtApi11;

typedef int32_t (*FxRtGetApi11Fn)(uint32_t requestedAbi, FxRtApi11* api);
FX_API int32_t fxGetRealtimeApiD3D11(uint32_t requestedAbi, FxRtApi11* api);

#ifdef __cplusplus
}
#endif
