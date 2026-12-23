#include <iostream>
#include <vector>
#include <windows.h>

#ifdef SAMPLE_VULKAN
#include <vulkan/vulkan.h>
int main() {
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.apiVersion = VK_API_VERSION_1_1;
    VkInstanceCreateInfo info{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    info.pApplicationInfo = &app;
    VkInstance instance{};
    if (vkCreateInstance(&info, nullptr, &instance)) return 1;
    uint32_t n = 0;
    if (vkEnumeratePhysicalDevices(instance, &n, nullptr) || !n) return 2;
    std::vector<VkPhysicalDevice> devices(n);
    if (vkEnumeratePhysicalDevices(instance, &n, devices.data())) return 3;
    for (uint32_t i=0; i<n; ++i) {
        VkPhysicalDeviceProperties p{};
        vkGetPhysicalDeviceProperties(devices[i], &p);
        if (p.deviceType == VK_PHYSICAL_DEVICE_TYPE_CPU) continue;
        std::cout << std::dec << i << '\t' << std::hex << p.vendorID << '-' << p.deviceID
                  << '\t' << std::dec << p.driverVersion << '\t' << p.deviceName << '\n';
    }
    vkDestroyInstance(instance, nullptr);
    return 0;
}
#else
#include <dxgi1_2.h>
#include <wrl/client.h>
#include <winternl.h>
#include <d3dkmthk.h>
#include <set>
using Microsoft::WRL::ComPtr;
static bool displayOnly(LUID id) {
    D3DKMT_OPENADAPTERFROMLUID open{id};
    if (D3DKMTOpenAdapterFromLuid(&open)) return false;
    D3DKMT_ADAPTERTYPE type{};
    D3DKMT_QUERYADAPTERINFO query{open.hAdapter, KMTQAITYPE_ADAPTERTYPE, &type, sizeof(type)};
    auto status = D3DKMTQueryAdapterInfo(&query);
    D3DKMT_CLOSEADAPTER close{open.hAdapter};
    (void)D3DKMTCloseAdapter(&close);
    return !status && (!type.RenderSupported || type.IndirectDisplayDevice || type.SoftwareDevice);
}
int main() {
    ComPtr<IDXGIFactory1> factory;
    std::set<std::pair<LONG,DWORD>> seen;
    if (FAILED(CreateDXGIFactory1(IID_PPV_ARGS(&factory)))) return 1;
    for (UINT i=0;; ++i) {
        ComPtr<IDXGIAdapter1> a;
        auto hr = factory->EnumAdapters1(i, &a);
        if (hr == DXGI_ERROR_NOT_FOUND) break;
        DXGI_ADAPTER_DESC1 p{};
        if (FAILED(hr) || FAILED(a->GetDesc1(&p))) return 2;
        if (p.Flags & (DXGI_ADAPTER_FLAG_SOFTWARE | DXGI_ADAPTER_FLAG_REMOTE)) continue;
        auto id = p.AdapterLuid;
        if (displayOnly(id) || !seen.emplace(id.HighPart, id.LowPart).second) continue;
        LARGE_INTEGER v{};
        if (FAILED(a->CheckInterfaceSupport(__uuidof(IDXGIDevice), &v))) v.QuadPart = 0;
        char name[1024]{};
        WideCharToMultiByte(CP_UTF8, 0, p.Description, -1, name, sizeof(name), nullptr, nullptr);
        std::cout << std::dec << i << '\t' << std::hex << p.VendorId << '-' << p.DeviceId
                  << '\t' << std::dec << HIWORD(v.HighPart) << '.' << LOWORD(v.HighPart)
                  << '.' << HIWORD(v.LowPart) << '.' << LOWORD(v.LowPart) << '\t' << name << '\n';
    }
    return 0;
}
#endif
