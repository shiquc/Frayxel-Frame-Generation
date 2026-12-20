# v0.7.0-dev5 · 三后端实时 SDK 验证

2026-12-18，Windows x64 Release，VS 2026、MSVC 19.50、Windows SDK 10.0.26100、CMake 4.2.1。使用支持 SPIR-V 的 DXC 1.9.2602.17 和 Vulkan 1.4.350 头文件及导入库。DLL 内嵌计算着色器。此次交付包含 dev3 的 D3D12 实时流、dev4 的 Vulkan 实时流和 dev5 的接口及分发调整。

[完整包](https://github.com/shiquc/Frayxel-Frame-Generation/blob/91ec797f04bb5a6ba70c2068feae73624a7a5896/packages/Frayxel-SDK-0.7.0-dev5-win64.zip) · [D3D11](https://github.com/shiquc/Frayxel-Frame-Generation/blob/91ec797f04bb5a6ba70c2068feae73624a7a5896/packages/Frayxel-SDK-0.7.0-dev5-D3D11-win64.zip) · [D3D12](https://github.com/shiquc/Frayxel-Frame-Generation/blob/91ec797f04bb5a6ba70c2068feae73624a7a5896/packages/Frayxel-SDK-0.7.0-dev5-D3D12-win64.zip) · [Vulkan](https://github.com/shiquc/Frayxel-Frame-Generation/blob/91ec797f04bb5a6ba70c2068feae73624a7a5896/packages/Frayxel-SDK-0.7.0-dev5-Vulkan-win64.zip) · [接入指南](../../integration.md)

## 结果

| 适配器 | 驱动 | D3D12 实时 | Vulkan 实时 |
| --- | --- | --- | --- |
| AMD Radeon(TM) Graphics，0 | 31.0.21923.11000 | 通过，收到分段计时 | 通过，收到分段计时 |
| NVIDIA T600 Laptop GPU，1 | 32.0.15.7703 | 通过，收到分段计时 | 通过，收到分段计时 |

- 默认适配器的 CTest 12/12 通过，覆盖原 D3D11 纹理和实时测试、三后端 RGB10 快测、D3D12 和 Vulkan 双帧动态资源测试及[实时流测试](../../../tests/realtime_native.cpp)。另在适配器 1 运行两项原生实时流测试。Python unittest 共 142 项，135 项通过，7 项跳过。
- 持续改写同一输入，逐字节对比同后端独立保留 A/B 的双帧结果。覆盖 RGBA8、BGRA8 转 RGBA8、RGB10A2、RGBA16 UNORM 和 RGBA16F。验证首帧、2×、4×、零输出后继续 3×、稀疏相位、时间倒退、手动重置、奇数尺寸和格式切换。检查错误 ABI、短函数表、无效掩码、输出别名和超预算拒绝。
- 丢弃已录制命令并取消后，下一帧与取消前的历史配对。推迟完成栅栏标记，确认未完成槽返回 `FXRT_NOT_READY`，变更分辨率后旧历史仍计入显存，回收后扣除。测试由宿主同步读回，SDK 不提交队列或阻塞等待。
- 在 813×183 的标准和性能档下，逐槽对照 3×、4× 整批结果。T600 上最初出现 D3D12 单槽与成对输出相差一个通道值的情况。对 DXIL 的非中点单槽和成对合成启用 `-Gis` 后通过，未放宽判定。此调整也影响原生双帧的成对合成，未测相对旧版的性能差异。
- [安装测试](../../../tests/sdk_install.ps1) 将每个组件安装至独立目录，分别构建直接链接与动态加载示例，核对七张原帧和七张生成帧的顺序。仅保留动态示例 EXE 时均输出七张原帧。另将三个头文件一起编译并链接完整包，验证三个 V1 入口。用 dev2 包的 D3D11 头文件和示例加载 dev5 DLL，顺序与张数正确。解压四份 ZIP，按清单核对了全部载荷的 SHA-256。

## 复测

按 [README](../../../README.md) 构建完整 SDK。下列命令假设构建目录为 `build/dev5`，显卡编号按本机情况调整。Vulkan SDK 未注册到环境时，可向安装测试传入 `-VulkanInclude` 和 `-VulkanLibrary`。

~~~powershell
ctest --test-dir build/dev5 -C Release --output-on-failure
.\build\dev5\Release\rt_d3d12_test.exe 1
.\build\dev5\Release\rt_vk_test.exe 1
.\tests\sdk_install.ps1 -Build build/dev5
$env:FRAYXEL_DLL = (Resolve-Path build/dev5/Release/frayxel_gpu.dll).Path
python -m unittest discover -s tests -q
~~~

## 验证范围

本轮使用合成纹理和单条有序队列。尚未验证真实游戏呈现、端到端延迟、长时间稳定性、跨队列所有权转移、设备移除和无时间戳硬件。原生实时 API 目前提供纯光流，D3D11 V1 仍支持原有模型和扩展选项。OptiScaler 接入安排在 dev6。
