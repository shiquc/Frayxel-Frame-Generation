# Frayxel Frame Generation

[作者的 B 站主页](https://space.bilibili.com/480169599?spm_id_from=333.33.0.0) · [MPL 2.0](LICENSE) · [任意时刻实测](docs/benchmarks/timestamps/README.md)

![FXFG 标准版 4× 帧生成，山路路标和山寺人物两个合成场景从左到右依次为输入帧 A、生成帧 1/4、1/2、3/4 和输入帧 B](docs/images/fxfg-4x-frames.webp)

**Frayxel（FXFG，帧跃）** 是 Windows x64 实时帧生成 SDK。输入两张相邻的 SDR 或 HDR 画面，一次双向光流估计即可生成 1～5 张中间帧。支持 **2×～6×**，无需游戏提供深度、运动矢量或模型文件。

## 下载与接入

**[下载 v0.7.5 完整 SDK](packages/Frayxel-SDK-0.7.5-win64.zip)** · [D3D11](packages/Frayxel-SDK-0.7.5-D3D11-win64.zip) · [D3D12](packages/Frayxel-SDK-0.7.5-D3D12-win64.zip) · [Vulkan](packages/Frayxel-SDK-0.7.5-Vulkan-win64.zip)

[最近三个版本](packages/)均提供完整包及单后端包。开发包内含 DLL、头文件、导入库、CMake 配置和示例。按[接入指南](docs/integration.md)选择后端，宿主负责采集、帧调度和呈现。

| 档位 | 适用场景 | 光流 |
| --- | --- | --- |
| 标准版（默认） | 优先保留运动细节 | 全分辨率 |
| 性能版 | 高分辨率或 GPU 预算有限 | 半分辨率，输出保持原尺寸 |

v0.7.5 支持[指定任意插帧时刻](docs/integration.md#任意时刻插帧)，例如 18%、47%、76%。沿用五输出槽 V2，支持 SDR 和 [HDR](docs/integration.md#hdr-接入)。V1 宿主需更新头文件和 DLL，改用 `FXRT_ABI_V2` 并重新编译。

标准版沿用[遮挡边缘取色](docs/integration.md#遮挡边缘取色)。标准版继续保护[固定亮色准星、血条和文字](docs/integration.md#彩色-hud-保护)，保留[快速横移优化](docs/integration.md#快速横移)。两个档位均支持[自动转场检测](docs/integration.md#自动转场检测)。

## 应用集成案例

**[FluxScale](https://github.com/kldhsh123/FluxScale)** 是一款 Windows 实时插帧与超分辨率工具，已集成 Frayxel，可用于游戏、视频和其他窗口应用。

[下载 FluxScale](https://github.com/kldhsh123/FluxScale/releases) · [中文使用指南](https://github.com/kldhsh123/FluxScale/blob/main/readme/README.zh-CN.md)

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

除另有标注外，Frayxel 的源代码采用 [Mozilla Public License 2.0](LICENSE)（SPDX 标识 `MPL-2.0`）。个人和企业均可商用，允许闭源软件集成。对外分发时，请向接收者提供受 MPL 保护的文件及其修改版本的对应源码，并说明获取方式。仅供个人自用或组织内部使用的修改无需公开。

第三方组件和素材的授权范围见[来源说明](PROVENANCE.md)。
