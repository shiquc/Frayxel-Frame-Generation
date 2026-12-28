# Frayxel Frame Generation

[作者的 B 站主页](https://space.bilibili.com/480169599?spm_id_from=333.33.0.0) · [MIT](LICENSE) · [三档实测](docs/benchmarks/half_luma/)

![Frayxel 4× 游戏插帧对比：上排为行驶中的赛车，下排为墙上的雪人标志。每排从左到右依次为输入帧 A、生成帧 1/4、1/2、3/4 和输入帧 B。](docs/images/fxfg-4x-gameplay.webp)

**Frayxel（FXFG，帧跃）** 是实时帧生成 SDK。输入两张相邻的 SDR 或 HDR 画面，一次双向光流估计即可生成 1～5 张中间帧。支持 **2×～6×**，无需游戏提供深度、运动矢量或模型文件。

## 下载与接入

| 平台 | SDK 下载 | 源码 | 接入与实测 |
|---|---|---|---|
| Windows x64 | [v0.8.1 正式包及历史版本](packages/windows/) | [原生实现](native/) · [着色器](frayxel/) | [接入指南](docs/integration.md) |
| Android Vulkan | [v0.9.1 双架构开发包](packages/android/Frayxel-SDK-0.9.1-Vulkan-android-dev.zip) · [校验说明](packages/android/) | [安卓源码](native/android/) · [光流与合成](native/android/shaders/midpoint.hlsl) · [Vulkan 调度](native/android/core/realtime_vk.inl) | [接入指南](native/android/INTEGRATION.md) · [K80 Ultra 实测](experiments/android091/) |

### Windows x64

**[下载 v0.8.1 完整 SDK](packages/windows/Frayxel-SDK-0.8.1-win64.zip)** · [D3D11](packages/windows/Frayxel-SDK-0.8.1-D3D11-win64.zip) · [D3D12](packages/windows/Frayxel-SDK-0.8.1-D3D12-win64.zip) · [Vulkan](packages/windows/Frayxel-SDK-0.8.1-Vulkan-win64.zip)

[最新三个正式版本及永久保留的稳定版 v0.7.5](packages/windows/)均提供完整包及单后端包。开发包内含 DLL、头文件、导入库、CMake 配置和示例。按[接入指南](docs/integration.md)选择后端，宿主负责采集、帧调度和呈现。

| 档位 | 适用场景 | 光流（计算与存储精度） | 相对画质 | 相对性能（中位数） |
| --- | --- | --- | ---: | ---: |
| 标准（默认） | 优先保留运动细节 | 全分辨率（FP16 + FP32） | 1 | 1 |
| 平衡 | 降低 SDR 亮度数据的读写开销 | 全分辨率（FP16 + FP32 + UNORM8） | 0.9996 | 约 1.17× |
| 性能 | 高分辨率或 GPU 预算有限 | 半分辨率（FP16 + FP32 + UNORM8），输出保持原尺寸 | 0.9110 | 约 1.62× |

[实测估算](docs/benchmarks/half_luma/)以标准档为 1，两列均越高越好。画质指数为标准档与各档的总平方误差之比，覆盖 26 段 SDR 录像、两张显卡、三个后端的 2× 和 4×，不能直接换算成肉眼画质损失。

性能只统计插帧 GPU 耗时。T600 和 AMD Radeon 核显在 D3D11 1080p 下各测 3 个场景、2×～6× 共 5 个倍率。每组先用标准档耗时中位数除以对应档位耗时中位数，再取 30 组比值的中位数。实测范围为平衡档 1.08×～1.36×、性能档 1.28×～2.18×，其他显卡和场景可能更低。

平衡档和性能档仅在 SDR 下用 UNORM8 存储最细两层的搜索亮度。HDR10 PQ 和 scRGB 沿用原精度。

v0.8.1 更新三个后端的 V2 [性能档](docs/integration.md#合成档位)。已使用 `FXRT_PERFORMANCE` 和 `FXRT_HALF_FLOW`、且 `lumaMode = 0` 的宿主只需更新 DLL。标准档和平衡档保持不变。

v0.8.1 支持[指定任意插帧时刻](docs/integration.md#任意时刻插帧)，例如 18%、47%、76%。沿用五输出槽 V2，支持 SDR 和 [HDR](docs/integration.md#hdr-接入)。V1 宿主需更新头文件和 DLL，改用 `FXRT_ABI_V2` 并重新编译。

标准和平衡档共用[遮挡边缘取色](docs/integration.md#遮挡边缘取色)、[固定亮色准星、血条和文字保护](docs/integration.md#彩色-hud-保护)及[快速横移优化](docs/integration.md#快速横移)。三档均支持[自动转场检测](docs/integration.md#自动转场检测)。

v0.8.4 源码加强了标准档和平衡档的 SDR 固定文字和图标边缘保护。此更新尚未包含在上方 v0.8.1 下载包中。[双卡回归记录](docs/benchmarks/hud084/)

v0.9.0 源码支持三后端[按需合成](docs/integration.md#按需合成)。同一对原帧只计算一次光流，宿主可多次选择输出时刻。原 V2 批量接口保持兼容。[双卡回归和耗时](docs/benchmarks/cache090/)

v0.9.1 源码在标准档和平衡档的 SDR 光流合成中加入画面边缘修正。转动视角时，利用仍在画面内的纹理补回部分断裂的轮廓。三个颜色通道共用同一亮度偏移，降低从其他物体带入颜色的风险。快速转向和近距离遮挡仍可能出现错位。上方下载包仍为 v0.8.1。

## 应用集成案例（博主/个人集成）

**作者本人案例：** [**下载 OptiScaler GameFrame 集成示例（Releases）**](https://github.com/shiquc/Frayxel-Frame-Generation/releases/latest)

---

**[FluxScale](https://github.com/kldhsh123/FluxScale)** 是一款 Windows 实时插帧与超分辨率工具，已集成 Frayxel，可用于游戏、视频和其他窗口应用。

[下载 FluxScale](https://github.com/kldhsh123/FluxScale/releases) · [中文使用指南](https://github.com/kldhsh123/FluxScale/blob/main/readme/README.zh-CN.md) · [博主：开朗的火山河123 的 B 站主页](https://b23.tv/qoFEgpC)

---

**[FrameGen Manager-Next](https://github.com/XiaoQAQ10086/FrameGen-Manager-Next)** 是一款 Windows 游戏帧生成管理工具，可扫描游戏库，为不同游戏部署和配置帧生成/超分方案，并支持一键还原。

[下载 FrameGen Manager-Next](https://github.com/XiaoQAQ10086/FrameGen-Manager-Next/releases/latest) · [中文项目说明](https://github.com/XiaoQAQ10086/FrameGen-Manager-Next#readme) · [博主：老表是饭桶 的 B 站主页](https://space.bilibili.com/627382426)

## 从源码快速试用

安装 Visual Studio C++ 桌面工具、Windows SDK 和 CMake 3.20+。在项目根目录构建 D3D11 命令行工具，用两张同尺寸图片试一次 4× 帧生成。

~~~powershell
cmake -S . -B build -A x64
cmake --build build --config Release
.\build\Release\frayxel.exe A.png B.png mid.png --multiplier 4
~~~

输出 `mid-1.png`、`mid-2.png`、`mid-3.png`，分别对应两帧之间的 1/4、1/2、3/4 时刻。构建全部后端需安装 Vulkan SDK 和支持 SPIR-V 的 DXC，并在首条命令追加 `-DFRAYXEL_NATIVE_SDR=ON`。

## 项目导航

[示例](samples/) · [测试](tests/) · [实验目录](experiments/) · [通用工具](tools/) · [多机 GPU 测试](tools/gpu_test/)

[命令行与训练手册](docs/reference.md) · [开发路线](ROADMAP.md) · [全部评测](docs/benchmarks/) · [代码与权重来源](PROVENANCE.md)

## 许可证

除另有标注外，Frayxel 的源代码和当前 SDK 采用 [MIT 许可证](LICENSE)。允许商用、修改、再分发和闭源集成，无需公开修改后的源码。分发软件副本或其实质性部分时，请保留版权声明和许可声明。

历史版本请查看[下载页](packages/windows/)和包内的许可证。第三方组件和素材沿用各自的许可，详见[来源说明](PROVENANCE.md)。

---

## English

**[Download the OptiScaler GameFrame integration example (Releases)](https://github.com/shiquc/Frayxel-Frame-Generation/releases/latest)** · [Download the Frayxel SDK](#download-and-integration) · [Integration example](#integration-example-independent-creators-and-developers)

**Frayxel (FXFG)** is a real-time frame generation SDK for Windows x64 and Android Vulkan. Given two consecutive SDR or HDR frames, it estimates bidirectional optical flow once and generates up to five intermediate frames. It supports **2× to 6×** frame generation without game-provided depth buffers, motion vectors, or model files.

The image above shows 4× generation in Standard mode. From left to right, each sequence shows input A, the generated frames at 25%, 50%, and 75%, and input B.

### Download and integration

**Android Vulkan** · [Development SDK for arm64-v8a and x86_64](packages/android/) · [Source](native/android/) · [Integration](native/android/INTEGRATION.md)

**Windows x64** · [Native source](native/) · [Shaders](frayxel/)

**[Download the full v0.8.1 SDK](packages/windows/Frayxel-SDK-0.8.1-win64.zip)** · [D3D11](packages/windows/Frayxel-SDK-0.8.1-D3D11-win64.zip) · [D3D12](packages/windows/Frayxel-SDK-0.8.1-D3D12-win64.zip) · [Vulkan](packages/windows/Frayxel-SDK-0.8.1-Vulkan-win64.zip)

The [three latest releases and the permanently retained stable release v0.7.5](packages/windows/) are available as full SDKs and individual backend packages. Each package includes DLLs, headers, import libraries, CMake configuration files, and examples. See the [integration guide](docs/integration.md) for backend requirements. The host application handles capture, frame scheduling, and presentation.

| Mode | Best suited for | Optical flow (compute and storage formats) | Relative quality | Relative speed (median) |
| --- | --- | --- | ---: | ---: |
| Standard (default) | Preserving motion detail | Full resolution (FP16 + FP32) | 1 | 1 |
| Balanced | Reducing SDR luminance bandwidth | Full resolution (FP16 + FP32 + UNORM8) | 0.9996 | ≈1.17× |
| Performance | High resolutions or a limited GPU budget | Half resolution (FP16 + FP32 + UNORM8), full-resolution output | 0.9110 | ≈1.62× |

Both indices use Standard as 1. Higher is better. Quality divides the total squared error of Standard by that of each mode across 26 SDR clips, two GPUs and three backends at 2× and 4×. It does not measure perceived quality loss.

Speed covers GPU frame generation time only. At 1080p in D3D11, we tested the T600 and integrated AMD Radeon GPU across three scenes and five multipliers (2×–6×). For each combination, we divided the median Standard time by the median time for the selected mode. The table reports the median of these 30 ratios. Results ranged from 1.08× to 1.36× for Balanced and 1.28× to 2.18× for Performance. Other GPUs and scenes may see smaller gains.

Balanced and Performance use UNORM8 for the two finest search luminance levels in SDR. HDR10 PQ and scRGB retain their previous precision.

Version 0.8.1 updates the V2 Performance preset on all three backends. Hosts already using `FXRT_PERFORMANCE` with `FXRT_HALF_FLOW` and `lumaMode = 0` only need to update the DLL. Standard and Balanced are unchanged. See the [quality and timing results](docs/benchmarks/half_luma/).

With v0.8.1, you can [choose when to generate each frame](docs/integration.md#任意时刻插帧). For example, a single request can generate frames at 18%, 47%, and 76% of the interval between A and B. The V2 API provides five output slots and supports SDR, [scRGB, and HDR10 PQ](docs/integration.md#hdr-接入). To migrate from V1, update the headers and DLLs, switch to `FXRT_ABI_V2`, and rebuild your application.

Standard and Balanced share [color selection at occlusion edges](docs/integration.md#遮挡边缘取色), protection for [stationary HUD elements](docs/integration.md#彩色-hud-保护), and extended motion search during [fast horizontal pans](docs/integration.md#快速横移). All three modes support [automatic scene cut detection](docs/integration.md#自动转场检测).

The v0.8.4 source improves edge protection for stationary SDR text and icons in Standard and Balanced. The v0.8.1 downloads above predate this change. [Regression results](docs/benchmarks/hud084/)

The v0.9.0 source supports [on-demand composition](docs/integration.md#按需合成) on all three backends. Hosts can request more output times from one cached flow field. The existing V2 batch API remains compatible. [Parity and timing results](docs/benchmarks/cache090/)

The v0.9.1 source adds border correction to Standard and Balanced SDR flow synthesis. During camera turns, it uses visible texture to recover broken contours near the screen edges. A shared brightness offset across RGB channels reduces color bleeding. Fast turns and nearby occluders can still cause misalignment. The downloads above remain at v0.8.1.

### Integration example (independent creators and developers)

[FluxScale](https://github.com/kldhsh123/FluxScale) integrates Frayxel into a Windows tool for real-time frame generation and upscaling in games, videos, and other applications.

[Download FluxScale](https://github.com/kldhsh123/FluxScale/releases) · [User guide in Chinese](https://github.com/kldhsh123/FluxScale/blob/main/readme/README.zh-CN.md) · [开朗的火山河123 on Bilibili](https://b23.tv/qoFEgpC)

### Quick start from source

Install the Visual Studio Desktop development with C++ workload, the Windows SDK, and CMake 3.20 or later. From the repository root, build the D3D11 command-line tool and try 4× generation with two images of the same dimensions.

~~~powershell
cmake -S . -B build -A x64
cmake --build build --config Release
.\build\Release\frayxel.exe A.png B.png mid.png --multiplier 4
~~~

The tool writes `mid-1.png`, `mid-2.png`, and `mid-3.png` at 25%, 50%, and 75% of the interval. To build all three backends, install the Vulkan SDK and a DXC build with SPIR-V support, then add `-DFRAYXEL_NATIVE_SDR=ON` to the first command.

### Project resources

[Examples](samples/) · [Tests](tests/) · [Experiments](experiments/) · [Tools](tools/) · [Portable GPU tests](tools/gpu_test/)

[CLI and training reference](docs/reference.md) · [Roadmap](ROADMAP.md) · [Benchmarks](docs/benchmarks/) · [Code and model provenance](PROVENANCE.md)

### License

Unless otherwise indicated, the Frayxel source code and current SDK are available under the [MIT License](LICENSE). Commercial use, modification, redistribution, and integration into closed-source software are permitted. Include the copyright and permission notices in all copies or substantial portions of the software.

For [earlier releases](packages/windows/), check the license included in each package. Third-party components and assets retain their respective licenses. See [Provenance](PROVENANCE.md) for details.
