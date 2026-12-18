#pragma once
#include <d3d12.h>
#ifdef FX12_BUILD
#define FX12_API __declspec(dllexport)
#else
#define FX12_API __declspec(dllimport)
#endif

#ifdef __cplusplus
extern "C" {
#endif
typedef struct FxD3D12 FxD3D12;
// Fixed bindings, 2..4x. Two single-mip SDR textures of equal size and format.
// RGBA8, RGB10A2, RGBA16 UNORM or RGBA16F. BGRA8 input uses RGBA8 output.
// Supply exactly multiplier-1 distinct matching UAV textures. Optional 121
// finite weights for 2x only, copied on creation. Context retains resources.
FX12_API FxD3D12* fxCreateD3D12(ID3D12Device* device, ID3D12Resource* a, ID3D12Resource* b,
                               unsigned multiplier, ID3D12Resource* const* outputs,
                               unsigned outputCount, const float* weights);
// Record on the host's open DIRECT/COMPUTE list outside render passes.
// A/B: NON_PIXEL_SHADER_RESOURCE. Outputs: UNORDERED_ACCESS. States unchanged.
// Rebind host heaps, root signature, parameters and PSO afterwards. Order
// calls on one queue. Host owns external hazards, submission and fences.
FX12_API int fxRecordD3D12(FxD3D12* context, ID3D12GraphicsCommandList* commands);
// Destroy only after GPU completion and after discarding any unsubmitted lists.
FX12_API void fxDestroyD3D12(FxD3D12* context);
FX12_API const char* fxErrorD3D12(void);
#ifdef __cplusplus
}
#endif
