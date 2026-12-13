#pragma once
#include <stddef.h>
#include <stdint.h>

#ifdef FRAYXEL_BUILD
#define FX_API __declspec(dllexport)
#else
#define FX_API __declspec(dllimport)
#endif

#ifdef __cplusplus
extern "C" {
#endif

// A context owns a hardware D3D11 device. Use it on one thread at a time.
// adapter = -1 selects the hardware adapter with the most dedicated memory.
typedef struct FxContext FxContext;
typedef struct FxTiming {
    double flow_ms;
    double fusion_ms;
} FxTiming;

FX_API FxContext* fxCreate(const wchar_t* shader, int adapter);
FX_API const wchar_t* fxAdapter(FxContext* context);
FX_API const char* fxLastError(void);
FX_API void fxDestroy(FxContext* context);

// Packed RGBA8, width*height*4 bytes each. Input alpha is ignored.
// weights: 121 floats in row-major w, b, out, bias order. Null selects flow only.
// Returns 0 on success. Timing excludes uploads, readback and compilation.
FX_API int fxMidpoint(FxContext* context, unsigned width, unsigned height,
                      const uint8_t* a, const uint8_t* b, const float* weights,
                      uint8_t* result, FxTiming* timing);

// Each index is y*width+x. Each record contains 8+8 features, 3+3+3 RGB values.
// This path runs the exact motion and candidate shaders used at inference.
FX_API int fxSamples(FxContext* context, unsigned width, unsigned height,
                     const uint8_t* a, const uint8_t* b, const uint32_t* indices,
                     unsigned count, float* records);

#ifdef __cplusplus
}
#endif
