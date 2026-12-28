#if __ANDROID_API__ < 29
#error Android API level 29 or newer is required
#endif
#include <frayxel_rt_vk.h>
static_assert(sizeof(void*) == 8 && FX_MAX_OUTPUTS == 5 && FXRT_ABI_V2 == 0x20000u);
extern "C" FXVK_API uint32_t fxGetVersion(void) {
    return (FX_VERSION_MAJOR << 24) | (FX_VERSION_MINOR << 16) | FX_VERSION_PATCH;
}
