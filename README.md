# <img src="docs/images/frayxel-fx.svg" width="48" height="48" align="middle" alt=""> Frayxel Frame Generation

[作者的 B 站主页](https://space.bilibili.com/480169599?spm_id_from=333.33.0.0) · [MIT](LICENSE) · [English](#english)

![Frayxel 4× 游戏插帧对比：上排为行驶中的赛车，下排为墙上的雪人标志。每排从左到右依次为输入帧 A、生成帧 1/4、1/2、3/4 和输入帧 B。](docs/images/fxfg-4x-gameplay.webp)

**Frayxel（FXFG，帧跃）** 是一款实时插帧 SDK。它利用 GPU 双向光流，在两张相邻画面之间生成 1～5 张中间帧，支持 **2×～6× 插帧** 和 **SDR / HDR**。

只需输入画面，无需运动矢量、深度缓冲或 AI 模型。SDK 自动检测场景切换，标准档和平衡档还针对遮挡边缘、快速横移和固定 HUD 做了优化。宿主负责采集、调度和显示。

## 应用集成案例

<img src="docs/images/apps/magpie.png" width="20" height="20" align="middle" alt=""> [Magpie](https://github.com/SAOG0721/Magpie) · 为 Windows 游戏和应用提供实时缩放与插帧 · [下载](https://github.com/SAOG0721/Magpie/releases) · [关于转生成骚杰这档事的 B 站主页](https://space.bilibili.com/342877436)

<img src="docs/images/frayxel-fx.svg" width="20" height="20" align="middle" alt=""> [OptiScaler、GameFrame（Windows）和 VideoFrame（Android）](https://github.com/shiquc/Frayxel-Frame-Generation/releases) · 作者提供的集成示例 · [下载](https://github.com/shiquc/Frayxel-Frame-Generation/releases/latest)

<img src="docs/images/apps/fluxscale.png" width="20" height="20" align="middle" alt=""> [FluxScale](https://github.com/kldhsh123/FluxScale) · Windows 实时插帧与超分辨率工具 · [下载](https://github.com/kldhsh123/FluxScale/releases) · [开朗的火山河123 的 B 站主页](https://b23.tv/qoFEgpC)

<img src="docs/images/apps/framegen-manager-next.png" width="20" height="20" align="middle" alt=""> [FrameGen Manager-Next](https://github.com/XiaoQAQ10086/FrameGen-Manager-Next) · 按游戏部署、配置和还原帧生成方案 · [下载](https://github.com/XiaoQAQ10086/FrameGen-Manager-Next/releases/latest) · [老表是饭桶的 B 站主页](https://space.bilibili.com/627382426)

<img src="docs/images/apps/alvr.png" width="20" height="20" align="middle" alt=""> [ALVR](https://github.com/JeanueOW/ALVR) · 在 PC VR 无线串流中集成 Frayxel 插帧 · [下载](https://github.com/JeanueOW/ALVR/releases/latest) · [Beadmoce 的 B 站主页](https://space.bilibili.com/2287284)

<img src="docs/images/apps/frameglide.png" width="20" height="20" align="middle" alt=""> [FrameGlide Predict](https://github.com/lrylnx/WindowInterp-Releases "原名 WindowInterp") · Apple 芯片 Mac 上的游戏与视频插帧 · [下载](https://github.com/lrylnx/WindowInterp-Releases/releases/latest) · [娜拉克希丝的 B 站主页](https://space.bilibili.com/2527555)

<img src="docs/images/frayxel-fx.svg" width="20" height="20" align="middle" alt=""> [FXFG for ReShade](https://github.com/JeanueOW/fxfg-reshade) · 通过 ReShade 为游戏提供低延迟插帧 · [下载](https://github.com/JeanueOW/fxfg-reshade/releases/latest) · [Beadmoce 的 B 站主页](https://space.bilibili.com/2287284)

<img src="docs/images/apps/nr-nexus.svg" width="20" height="20" align="middle" alt=""> [DLSS5-NR-Nexus](https://github.com/williamstosh/DLSS5-NR-Nexus) · 支持 Frayxel 插帧、超分辨率和自动 HDR 的 ReShade 插件 · [下载](https://github.com/williamstosh/DLSS5-NR-Nexus/releases/latest)

## 下载与接入

| 平台 | 图形后端 | SDK 下载 | 开发资料 |
|---|---|---|---|
| Windows x64 | D3D11、D3D12、Vulkan | [v0.9.1 正式版](packages/windows/Frayxel-SDK-0.9.1-win64.zip) | [接入指南](docs/integration.md) · [源码](native/) |
| Android ARM64 / x86_64 | Vulkan | [v0.9.1 开发版](packages/android/Frayxel-SDK-0.9.1-Vulkan-android-dev.zip) | [接入指南](native/android/INTEGRATION.md) · [源码](native/android/) |
| Linux x86_64 | Vulkan | [v0.9.2 开发版](packages/linux/Frayxel-SDK-0.9.2-Vulkan-linux-x86_64-dev.tar.gz) | [校验与测试](packages/linux/) · [接入指南](native/linux/) · [源码构建](native/linux/BUILD.md) |

Linux 开发包包含共享库、C ABI V2 头文件和无窗口示例。解压后在包内执行 `bash check.sh --full`。已在 WSL2 中验证，原生 Ubuntu、Arch Linux 和 SteamOS 仍待测试。

Windows v0.9.1 支持[复用光流、按需合成](docs/integration.md#按需合成)，并改进了 SDR 画面边缘和固定文字的保护。[单后端下载与历史版本](packages/windows/)

**源码 v0.9.2** 在 Windows 三后端和 Linux Vulkan 上默认启用 [2× 至 6× 分档光流](experiments/ranked_flow_win/SYNC.md)，覆盖 SDR、scRGB 和 HDR10 PQ。标准档和平衡档加入运动候选排序和[栏杆校正](experiments/film_line_flow_win/bands/BALANCED.md)，性能档使用精简方案。三档都做局部光流平滑并调整合成。标准档和平衡档的固定轮廓保护与画面边缘修正也已适配 HDR。

感谢 lrylnx 的 [Film Line Flow](https://github.com/shiquc/Frayxel-Frame-Generation/pull/4) 和 [Ranked Flow v6](https://github.com/shiquc/Frayxel-Frame-Generation/pull/5)。[Android 源码](native/android/)可选开启。现有下载包未随本次同步更新。

## 插帧档位

| 档位 | 主要特点 | 画质指数 | 插帧速度 |
|---|---|---:|---:|
| 标准 | 优先保留运动细节 | 1.0000 | 1.00× |
| 平衡 | 保留全分辨率光流，减少 SDR 显存读写 | 0.9996 | 约 1.17× |
| 性能 | 降低光流分辨率，保留原尺寸输出 | 0.9110 | 约 1.62× |

[Windows v0.8.1 实测](docs/benchmarks/half_luma/)以标准档为 1。画质指数根据 26 段 SDR 录像的误差计算，仅供参考。插帧速度按 D3D11 1080p 的 GPU 耗时折算，不代表游戏帧率增幅。安卓见 [K80 Ultra 实测](experiments/android/v0.9.1/)。

## Windows 源码快速试用

安装 Visual Studio C++ 桌面工具、Windows SDK 和 CMake 3.20+。在项目根目录构建 D3D11 命令行工具，用两张同尺寸图片试一次 4× 帧生成。

~~~powershell
cmake -S . -B build -A x64
cmake --build build --config Release
.\build\Release\frayxel.exe A.png B.png mid.png --multiplier 4
~~~

输出 `mid-1.png`、`mid-2.png`、`mid-3.png`，分别对应两帧之间的 1/4、1/2、3/4 时刻。构建全部后端需安装 Vulkan SDK 和支持 SPIR-V 的 DXC，并在首条命令追加 `-DFRAYXEL_NATIVE_SDR=ON`。

## 项目导航

[历史版本与单后端包](packages/windows/) · [示例](samples/) · [测试](tests/) · [实验目录](experiments/) · [通用工具](tools/) · [多机 GPU 测试](tools/gpu_test/)

[命令行与训练手册](docs/reference.md) · [开发路线](ROADMAP.md) · [全部评测](docs/benchmarks/) · [代码与权重来源](PROVENANCE.md) · [Windows 图标](docs/images/frayxel-fx.ico)

## 许可证

除另有标注外，Frayxel 的源代码和当前 SDK 采用 [MIT 许可证](LICENSE)。允许商用、修改、再分发和闭源集成，无需公开修改后的源码。分发软件副本或其实质性部分时，请保留版权声明和许可声明。

历史版本以包内许可证为准。第三方组件和素材沿用各自的许可，详见[来源说明](PROVENANCE.md)。

---

## English

**Frayxel (FXFG)** is a real-time frame generation SDK. It uses GPU-based bidirectional optical flow to generate one to five intermediate frames between two consecutive images. It supports **2×–6× frame generation** in **SDR and HDR**.

Frayxel needs only the input images. It requires no game motion vectors, depth buffers, or AI models. All modes detect scene cuts. Standard and Balanced also handle occlusion edges, fast horizontal pans, and stationary HUD elements. The host handles capture, scheduling, and presentation.

### Integration examples

<img src="docs/images/apps/magpie.png" width="20" height="20" align="middle" alt=""> [Magpie](https://github.com/SAOG0721/Magpie) · Real-time scaling and frame generation for Windows · [Download](https://github.com/SAOG0721/Magpie/releases) · [关于转生成骚杰这档事 on Bilibili](https://space.bilibili.com/342877436)

<img src="docs/images/frayxel-fx.svg" width="20" height="20" align="middle" alt=""> [OptiScaler and GameFrame (Windows), VideoFrame (Android)](https://github.com/shiquc/Frayxel-Frame-Generation/releases) · Sample integrations by the SDK author · [Download](https://github.com/shiquc/Frayxel-Frame-Generation/releases/latest)

<img src="docs/images/apps/fluxscale.png" width="20" height="20" align="middle" alt=""> [FluxScale](https://github.com/kldhsh123/FluxScale) · Real-time frame generation and upscaling for Windows · [Download](https://github.com/kldhsh123/FluxScale/releases) · [开朗的火山河123 on Bilibili](https://b23.tv/qoFEgpC)

<img src="docs/images/apps/framegen-manager-next.png" width="20" height="20" align="middle" alt=""> [FrameGen Manager-Next](https://github.com/XiaoQAQ10086/FrameGen-Manager-Next) · Per-game setup, configuration and rollback · [Download](https://github.com/XiaoQAQ10086/FrameGen-Manager-Next/releases/latest) · [老表是饭桶 on Bilibili](https://space.bilibili.com/627382426)

<img src="docs/images/apps/alvr.png" width="20" height="20" align="middle" alt=""> [ALVR](https://github.com/JeanueOW/ALVR) · Frayxel frame generation for wireless PC VR streaming · [Download](https://github.com/JeanueOW/ALVR/releases/latest) · [Beadmoce on Bilibili](https://space.bilibili.com/2287284)

<img src="docs/images/apps/frameglide.png" width="20" height="20" align="middle" alt=""> [FrameGlide Predict](https://github.com/lrylnx/WindowInterp-Releases "Formerly WindowInterp · Game and video interpolation") · Frame interpolation on Apple silicon Macs · [Download](https://github.com/lrylnx/WindowInterp-Releases/releases/latest) · [娜拉克希丝 on Bilibili](https://space.bilibili.com/2527555)

<img src="docs/images/frayxel-fx.svg" width="20" height="20" align="middle" alt=""> [FXFG for ReShade](https://github.com/JeanueOW/fxfg-reshade) · Low-latency frame generation for games via ReShade · [Download](https://github.com/JeanueOW/fxfg-reshade/releases/latest) · [Beadmoce on Bilibili](https://space.bilibili.com/2287284)

<img src="docs/images/apps/nr-nexus.svg" width="20" height="20" align="middle" alt=""> [DLSS5-NR-Nexus](https://github.com/williamstosh/DLSS5-NR-Nexus) · ReShade add-on with Frayxel frame generation, upscaling and Auto HDR · [Download](https://github.com/williamstosh/DLSS5-NR-Nexus/releases/latest)

### Download and integration

| Platform | Graphics backends | SDK download | Resources |
|---|---|---|---|
| Windows x64 | D3D11, D3D12, Vulkan | [v0.9.1 release](packages/windows/Frayxel-SDK-0.9.1-win64.zip) | [Guide](docs/integration.md) · [Source](native/) |
| Android ARM64 / x86_64 | Vulkan | [v0.9.1 development](packages/android/Frayxel-SDK-0.9.1-Vulkan-android-dev.zip) | [Guide](native/android/INTEGRATION.md) · [Source](native/android/) |
| Linux x86_64 | Vulkan | [v0.9.2 development](packages/linux/Frayxel-SDK-0.9.2-Vulkan-linux-x86_64-dev.tar.gz) | [Checksums and tests](packages/linux/) · [Integration](native/linux/) · [Build](native/linux/BUILD.md) |

The Linux package includes a shared library, C ABI V2 headers and a headless sample. Run `bash check.sh --full` in the extracted directory. Tested under WSL2. Native Ubuntu, Arch Linux and SteamOS validation is pending.

Windows v0.9.1 reuses optical flow for [on-demand composition](docs/integration.md#按需合成) and improves SDR screen borders and stationary text. [Single-backend downloads and previous versions](packages/windows/)

**Source v0.9.2** enables [2×–6× motion refinement](experiments/ranked_flow_win/SYNC.md) on all three Windows backends and Linux Vulkan for SDR, scRGB and HDR10 PQ. Standard and Balanced rank motion candidates, apply [rail correction](experiments/film_line_flow_win/bands/BALANCED.md) and extend fixed-stroke and border protection to HDR. All three presets use local flow smoothing and revised composition.

Thanks to lrylnx for [Film Line Flow](https://github.com/shiquc/Frayxel-Frame-Generation/pull/4) and [Ranked Flow v6](https://github.com/shiquc/Frayxel-Frame-Generation/pull/5). [Android builds](native/android/) can opt in. Existing downloads predate this update.

### Frame generation modes

| Mode | When to use it | Quality index | Speedup |
|---|---|---:|---:|
| Standard | Prioritize motion detail | 1.0000 | 1.00× |
| Balanced | Reduce SDR memory traffic while keeping full-resolution flow | 0.9996 | ≈1.17× |
| Performance | Reduce flow resolution to save GPU time while retaining full-size output | 0.9110 | ≈1.62× |

[Windows v0.8.1 benchmarks](docs/benchmarks/half_luma/) use Standard as the baseline. The quality index compares total squared error across 26 SDR clips and does not quantify perceived quality. Speedups cover only GPU frame generation time at 1080p in D3D11. See [K80 Ultra results](experiments/android/v0.9.1/) for Android.

### Quick start on Windows

Install the Visual Studio Desktop development with C++ workload, the Windows SDK, and CMake 3.20 or later. From the repository root, build the D3D11 command-line tool and try 4× generation with two images of the same dimensions.

~~~powershell
cmake -S . -B build -A x64
cmake --build build --config Release
.\build\Release\frayxel.exe A.png B.png mid.png --multiplier 4
~~~

The tool writes `mid-1.png`, `mid-2.png`, and `mid-3.png` at 25%, 50%, and 75% of the interval. To build all three backends, install the Vulkan SDK and a DXC build with SPIR-V support, then add `-DFRAYXEL_NATIVE_SDR=ON` to the first command.

### Project resources

[Earlier releases and single-backend packages](packages/windows/) · [Examples](samples/) · [Tests](tests/) · [Experiments](experiments/) · [Tools](tools/) · [Portable GPU tests](tools/gpu_test/)

[CLI and training reference](docs/reference.md) · [Roadmap](ROADMAP.md) · [Benchmarks](docs/benchmarks/) · [Code and model provenance](PROVENANCE.md) · [Windows icon](docs/images/frayxel-fx.ico)

### License

Unless otherwise indicated, the Frayxel source code and current SDK are available under the [MIT License](LICENSE). Commercial use, modification, redistribution, and integration into closed-source software are permitted. Include the copyright and permission notices in all copies or substantial portions of the software.

For earlier releases, check the license included in each package. Third-party components and assets retain their respective licenses. See [Provenance](PROVENANCE.md) for details.
