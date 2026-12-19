# Frayxel Frame Generation

![FXFG 标准版 4× 帧生成：山路过弯合成场景中，路标在两张输入帧和三张中间帧中的变化](docs/images/fxfg-4x-mountain-road.webp)

![FXFG 标准版 4× 帧生成：山寺突进合成场景中，人物发髻在两张输入帧和三张中间帧中的变化](docs/images/fxfg-4x-temple.webp)

**Frayxel（FXFG，帧跃）** 是 Windows x64 实时帧生成 SDK。输入两张相邻的 SDR 画面，一次双向光流估计即可生成 1～3 张中间帧。支持 **2×、3×、4×**，无需游戏提供深度、运动矢量或模型文件。

## 下载与接入

**[下载 v0.7.0-dev13 完整 SDK](packages/Frayxel-SDK-0.7.0-dev13-win64.zip)** · [D3D11](packages/Frayxel-SDK-0.7.0-dev13-D3D11-win64.zip) · [D3D12](packages/Frayxel-SDK-0.7.0-dev13-D3D12-win64.zip) · [Vulkan](packages/Frayxel-SDK-0.7.0-dev13-Vulkan-win64.zip)

开发包内含 DLL、头文件、导入库、CMake 配置和示例。按[接入指南](docs/integration.md)选择后端，宿主负责采集、帧调度和呈现。

| 档位 | 适用场景 | 光流 |
| --- | --- | --- |
| 标准版（默认） | 优先保留运动细节 | 全分辨率 |
| 性能版 | 高分辨率或 GPU 预算有限 | 半分辨率，输出保持原尺寸 |

三个后端默认开启[自动转场检测](docs/integration.md#自动转场检测)。检测到硬切时，直接选用时间更近的原帧，避免把两个场景混在一起。已有 V1 接入无需修改接口。

## 从源码快速试用

安装 Visual Studio C++ 桌面工具、Windows SDK 和 CMake 3.20+。在项目根目录构建 D3D11 命令行工具，用两张同尺寸图片试一次 4× 帧生成。

~~~powershell
cmake -S . -B build -A x64
cmake --build build --config Release
.\build\Release\frayxel.exe A.png B.png mid.png --multiplier 4
~~~

输出 `mid-1.png`、`mid-2.png`、`mid-3.png`，分别对应两帧之间的 1/4、1/2、3/4 时刻。构建全部后端需安装 Vulkan SDK 和支持 SPIR-V 的 DXC，并在首条命令追加 `-DFRAYXEL_NATIVE_SDR=ON`。

[转场实测](docs/benchmarks/BENCHMARK-v0.7.0-dev13.md) · [命令行与训练手册](docs/reference.md) · [开发路线](ROADMAP.md) · [全部评测](docs/benchmarks/) · [代码与权重来源](PROVENANCE.md)
