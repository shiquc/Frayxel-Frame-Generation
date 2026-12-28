# 实时接入示例

| 后端 | 工程 | 关键代码 |
| --- | --- | --- |
| D3D11 | [realtime_d3d11](realtime_d3d11/) | [纹理提交和输出](realtime_d3d11/main.cpp) |
| D3D12 | [realtime_native](realtime_native/) | [命令列表和同步](realtime_native/host12.h) |
| Vulkan | [realtime_native](realtime_native/) | [队列和图像](realtime_native/host_vk.h) |

将[完整 SDK](../packages/windows/)解压到仓库旁的 sdk 目录，从仓库根目录构建。Vulkan 还需安装 Vulkan SDK。

~~~powershell
cmake -S samples/realtime_d3d11 -B build/sample11 -A x64 -DCMAKE_PREFIX_PATH="$PWD/../sdk"
cmake --build build/sample11 --config Release
cmake -S samples/realtime_native -B build/sample12 -A x64 -DCMAKE_PREFIX_PATH="$PWD/../sdk" -DFRAYXEL_BACKEND=D3D12
cmake --build build/sample12 --config Release
~~~

Vulkan 将后端改为 Vulkan，并使用单独的构建目录。动态加载、直连和任意时刻插帧见[接入指南](../docs/integration.md)。
