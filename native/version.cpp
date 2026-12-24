#include <stdint.h>

// Resolve this export on the backend being queried, including in mixed-version hosts.
extern "C" __declspec(dllexport) uint32_t fxGetVersion(void) {
    return (FX_VERSION_MAJOR << 24) | (FX_VERSION_MINOR << 16) | FX_VERSION_PATCH;
}
