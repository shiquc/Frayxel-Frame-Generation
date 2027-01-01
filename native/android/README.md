# Frayxel Android Vulkan SDK

基于 v0.9.1 的原生开发版，使用 C ABI V2。目标为 Android API 29 及以上，支持 arm64-v8a 和 x86_64。构建入口独立于 Windows 工程。独立应用在仓库外维护。

[双架构开发包](../../packages/android/) · [Vulkan 后端](core/vk.cpp) · [实时执行链路](core/realtime_vk.inl) · [调度图](core/dispatch_graph.h) · [光流与合成 HLSL](shaders/midpoint.hlsl) · [着色器变体](shaders/variants.cmake)

[宿主接入说明](INTEGRATION.md) · [示例](sample/main.cpp) · [实时接口](include/frayxel_rt_vk.h) · [实验记录](../../experiments/android/)

## 在 Windows 上构建

设置 ANDROID_NDK_HOME 指向 NDK 根目录，将 CMake、Ninja、adb 和支持 SPIR-V 的 DXC 放入 PATH。也可用 FX_DXC 指定 dxc.exe 的完整路径。本次使用 NDK r30（30.0.16248370）、CMake 3.31.6 和 DXC 1.9.2602.17。

在本目录运行以下命令。

~~~powershell
.\build.cmd
.\test.cmd
~~~

构建会编译 45 个 SPIR-V 模块和两种 ABI，向 out 目录安装 SDK，再用已安装的库构建示例和测试。无参数测试检查 ELF、导出、动态依赖、16 KiB 段对齐、着色器合法性和 [实测版本的模块哈希](scripts/kernels.csv)。换用其他编译器版本可能改变哈希，需先核对生成差异。

## 可选分档光流构建

默认构建继续使用已实测的 45 个模块。要测试与桌面版同步的三个档位，在完整源码仓库的 `native/android` 下执行以下命令。选择独立的输出目录，避免覆盖默认版和真机记录。

~~~powershell
$work = Join-Path $env:TEMP 'frayxel-android-refined'
.\build.cmd -RefinedDir $work
.\test.cmd -RefinedDir $work
~~~

新版本使用 67 个模块，保留移动端搜索优化。标准档和平衡档增加候选排序、栏杆校正和 HDR 边缘保护，性能档使用轻量路径。三档均启用局部平滑和新合成。库和头文件位于 `$work\out`。在测试命令后追加 `-Serial` 和目标序列号可做设备回归。静态检查使用[独立哈希清单](scripts/kernels-refined.csv)，未完成真机画质、耗时和功耗验证。现有开发包不含这些改动。

## 设备验证

使用已连接并授权的设备或已启动的模拟器。用 adb devices 查看序列号后指定单台目标，以下以模拟器为例。

~~~powershell
adb devices
.\test.cmd -Serial emulator-5580
~~~

脚本按目标 ABI 选择本地库，在独立临时目录核对 SHA-256，运行 C ABI、示例和实时接口回归，最后清理设备端测试文件。对 ARM64 和 x86_64 分别通过后，可用 Python 3 运行 `python scripts/package.py` 生成本地开发包。重新构建产生新哈希后需要重新验证。

## 使用范围

- 应用优先使用平衡档，性能档启用半分辨率光流。标准档保留作兼容和回退。建议先查设备能力。
- 每对原帧计算一次光流。已知时刻使用批量输出，时刻未定时使用缓存光流按需合成。宿主负责同步、图像生命周期、过期帧处理和呈现。
- 在 Android 17 的 REDMI K80 Ultra 和 x86_64 模拟器通过验证。真机缺少可选的 RGBA16 UNORM 格式，已覆盖 RGBA16 浮点路径。尚未验证其他机型或游戏采集到屏幕显示的整条路径。
- MIT 许可见 [LICENSE](LICENSE)。构建时从本机 NDK 一并安装 NOTICE.toolchain。工具链需自行安装。
