# Frayxel 原生源码

Windows 使用[仓库根目录的 CMake 工程](../CMakeLists.txt)，Android 使用 [NDK 工程](android/CMakeLists.txt)。已发布的库在 [SDK 下载目录](../packages/)。

[Linux x86_64 Vulkan 开发版](../packages/linux/)使用独立的 [CMake 工程](linux/CMakeLists.txt)，复用 Android 的 Vulkan 实现、调度图和头文件，无需 NDK。Windows 和 Linux 默认启用分档光流、栏杆校正和 HDR 边缘保护。[Android](android/) 用 `-RefinedDir` 单独构建，默认保留原有 45 个着色器。各端共用[运动修正调度](flow_refinement.h)和 [DXIL 与 SPIR-V 编译变体](refinement.cmake)。

| 功能 | Windows x64 | Android 与 Linux Vulkan |
|---|---|---|
| 后端入口 | [D3D11](gpu.cpp) · [D3D12](d3d12.cpp) · [Vulkan](vk.cpp) | [Vulkan](android/core/vk.cpp) |
| 实时录制、缓存与回收 | [D3D11](realtime_d3d11.cpp) · [D3D12](realtime_d3d12.inl) · [Vulkan](realtime_vk.inl) | [Vulkan](android/core/realtime_vk.inl) |
| 计算调度与合成时刻 | [调度图](dispatch_graph.h) | [调度图](android/core/dispatch_graph.h) |
| 光流与合成 | [HLSL](../frayxel/midpoint.hlsl) | [HLSL](android/shaders/midpoint.hlsl) · [编译变体](android/shaders/variants.cmake) |
| 公开头文件 | [实时接口](frayxel_rt.h) | [实时接口](android/include/frayxel_rt.h) · [Vulkan 接口](android/include/frayxel_rt_vk.h) |
| 接入 | [Windows 指南](../docs/integration.md) | [Android 构建](android/) · [Android 接入](android/INTEGRATION.md) · [Linux 接入](linux/) |
