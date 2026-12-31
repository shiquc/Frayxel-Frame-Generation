#include <frayxel_rt_vk.h>
#include <stdio.h>
#include <stddef.h>
#ifndef FX_EXPECTED_VERSION
#define FX_EXPECTED_VERSION 0x00090001
#endif

_Static_assert(sizeof(FxRtPhases) == 24 && sizeof(FxRtConfig) == 32, "config/phase ABI");
_Static_assert(sizeof(FxRtApiVk) == 104 && sizeof(FxRtInputVk) == 104, "table/input ABI");
_Static_assert(sizeof(FxRtResult) == 24 && sizeof(FxRtTiming) == 40, "result/timing ABI");
_Static_assert(offsetof(FxRtInputVk,outputs) == 64 && FX_MAX_OUTPUTS == 5, "input layout");
int main(void) {
    FxRtApiVk api = { .structSize = sizeof(FxRtApiVk) };
    uint32_t v = fxGetVersion();
    if (v != FX_EXPECTED_VERSION || fxGetRealtimeApiVulkan(FXRT_ABI_V2,&api) != FXRT_OK ||
        api.abiVersion != FXRT_ABI_V2 || !api.record || !api.submitted || !api.destroy ||
        !api.retire || !api.reset || !api.cancel || !api.create || !api.getCaps ||
        !api.queryFormat || !api.pollTiming || !api.imageBytes || !api.lastError) return 1;
    printf("C ABI OK: core=%u.%u.%u, table=0x%08x, input=%zu bytes\n",
           v>>24,(v>>16)&255,v&65535,api.abiVersion,sizeof(FxRtInputVk));
    return 0;
}
