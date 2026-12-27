#pragma once
#include "phase_times.h"
#include <d3d11.h>
#include <wrl/client.h>

// Private to frayxel_gpu. Validation is shared by both C APIs, including
// warmup requests that must reject invalid outputs without changing history.
namespace fx11 {
void prepare(FxContext*, UINT width, UINT height, bool pure);
ID3D11Texture2D* sceneCut(FxContext*);
bool supportsCompactLuma(ID3D11Device*);
bool enableCompactLuma(FxContext*);
struct Queries {
    Microsoft::WRL::ComPtr<ID3D11Query> disjoint, start, flowEnd, end;
};
int submitBatch(FxContext*, ID3D11ShaderResourceView*, ID3D11ShaderResourceView*,
                const float*, UINT, ID3D11UnorderedAccessView* const*, UINT,
                bool allowOmissions = false, bool validateOnly = false, Queries* timing = nullptr,
                const float* times = nullptr, fxphase::Stage stage = fxphase::Stage::Batch);
constexpr int invalidBatch = -2;
}
