# Frayxel 0.9.2 · Linux x86_64 Vulkan 开发版

面向 C/C++ 宿主的 Vulkan 插帧 SDK。宿主提供连续画面、设备和队列，负责采集、提交、同步和显示。SDK 在宿主命令缓冲中录制计算命令，支持 2×～6× 插帧、非等距时刻、缓存光流、SDR、HDR10 和 scRGB。包内示例无需窗口系统。

已在 Debian WSL2 中用 Mesa 软件 Vulkan 和 Dozen 验证。原生 Ubuntu、Arch Linux、SteamOS 及 Steam Deck 仍待测试。WSL2 下的 GPU 结果使用 D3D12 转译，不能据此估算原生驱动的延迟或功耗。

## 在 Linux 上试跑

以下命令适用于预编译 SDK。仓库源码构建见 `native/linux/BUILD.md`。如下载的是带 `prebuilt/spv.h` 的独立源码包，先阅读源码包根目录的 `README.md`。

预编译包面向 x86_64、glibc 2.31 或更新版本。把压缩包复制到 Linux 用户主目录后解压，保留文件权限和符号链接。不要在禁止执行的共享文件夹内直接运行。

~~~bash
tar -xzf Frayxel-SDK-0.9.2-Vulkan-linux-x86_64-dev.tar.gz
cd Frayxel-Linux-x86_64
bash check.sh
~~~

运行需要 Bash、常用 GNU 工具、Vulkan 加载器及可用的 Vulkan 驱动。Ubuntu 上可用 `sudo apt install libvulkan1 vulkan-tools python3` 准备测试工具，另需与显卡匹配的 Vulkan 驱动。Python 3 仅用于额外检查输出内容和生成预览，使用标准库即可。

| 命令 | 验证内容 |
| --- | --- |
| `bash check.sh --abi` | 装载动态库，校验版本和 C 接口表。需要 libvulkan.so.1，无需可用的显卡。 |
| `bash check.sh` | 在第一个 Vulkan 设备上对两张合成画面执行 2× 至 6× 插帧并检查输出大小。 |
| `bash check.sh --software` | 指定 Mesa lavapipe 在 CPU 上跑同一测试，适合没有 Vulkan 显卡的虚拟机。 |
| `bash check.sh --rails` | 需要 Python 3。验证三档在同一组移动栏杆上的输出，写入对比图和中点误差，可加 `--software`。 |
| `bash check.sh --full` | 追加实时接口、切镜、HDR、HUD、插帧时刻及复用光流测试。有 Python 时也跑栏杆测试。可加 `--software`，运行可能较久。 |

每次生成一个独立的 `frayxel-test.*` 目录。查看 `report.txt` 的实际设备、档位、PASS 和 SKIP 行。若显示 llvmpipe，耗时反映的是 CPU 软件渲染。默认测试从上到下输出 2× 至 6× 共 15 张 320×180 中间帧。安装 Python 3 后，打开 `preview.png` 即可逐行查看，行内从左到右按时间排列。日志中的散列用于本机复查，不要求不同驱动逐字节一致。

若 ABI 检查失败，可用 `ldd bin/fx_abi` 查看依赖。若找不到设备，运行 `vulkaninfo --summary`，或先用 `--software` 验证。软件模式仅为本次运行指定驱动，不修改系统设置。

### 分档光流和栏杆校正

当前源码对 SDR、scRGB 和 HDR10 PQ 默认启用分档光流。标准档和平衡档在粗层补搜、排序并检查双向一致性，在估计结束后校正重复栏杆，合成时保护固定轮廓和画面边缘。性能档使用半分辨率光流，跳过候选排序和栏杆校正。三档都对局部运动做平滑，后续按需合成复用同一张运动图。

感谢 lrylnx 的 [Film Line Flow](https://github.com/shiquc/Frayxel-Frame-Generation/pull/4) 和 [Ranked Flow v6](https://github.com/shiquc/Frayxel-Frame-Generation/pull/5)。仓库中先前发布的 Linux v0.9.2 开发包仅含 SDR 栏杆校正，使用同步后的算法需重新构建。

`rails.png` 从左到右依次为标准、平衡、性能和解析参考中间帧。使用 640×360 灰度合成图，两帧间位移 7.5 像素，显示中心裁剪，误差按整幅图计算。该用例用于发现校正未生效等回归，无法代表真实游戏画质。若设备不支持紧凑亮度，示例会提示并将平衡档回退到标准档。用 `python3 -B rails.py bin/fx_pair --adapter 1` 可在另一张显卡上测试，直接执行会写入当前目录。

## 用自己的两帧画面测试

将两帧相同尺寸、无行填充的 RGBA8 数据按时间先后连续写入一个文件。例如输入 1280×720 时文件大小应为 7,372,800 字节。

~~~bash
bin/fx_pair 1280 720 balanced inputs.rgba result
~~~

可选 `standard`、`balanced`、`performance`，最后可再传设备序号，默认 0。文件 `result2.rgba` 至 `result6.rgba` 分别包含 1 至 5 张中间帧，不含输入帧。示例采用同步上传和读回，不能用整段运行时间估计游戏内开销。

## 接入 SDK

### 目录与链接

| 路径 | 用途 |
|---|---|
| `include/frayxel_rt_vk.h`、`include/frayxel_rt.h` | 实时 C ABI V2 和调用约定 |
| `include/frayxel_vk.h`、`include/frayxel.h` | 显式双帧接口、格式和版本常量 |
| `lib/libfrayxel_vk.so.0` | 运行时库，指向同目录的版本文件 |
| `FrayxelLinux.cmake` | 导入目标 `Frayxel::Vulkan` |
| `sample/main.cpp`、`sample/host_vk.h` | 设备初始化、图像上传、按需合成、同步和读回 |
| `bin/` | 无需编译的 ABI、插帧和实时测试程序 |

安装 CMake 3.22+、C++17 编译器和 Vulkan 开发包后，可在解压目录中重建示例。建议在独立目录运行示例，避免覆盖同名 RGBA 输出。

~~~bash
cmake -S sample -B sample-build -DCMAKE_BUILD_TYPE=Release
cmake --build sample-build
(cd sample-build && ./fx_pair)
~~~

宿主工程可将整个 SDK 放在项目的 `third_party/Frayxel-Linux-x86_64`，在创建应用目标 `my_app` 后添加以下两行。

~~~cmake
include("${CMAKE_CURRENT_SOURCE_DIR}/third_party/Frayxel-Linux-x86_64/FrayxelLinux.cmake")
target_link_libraries(my_app PRIVATE Frayxel::Vulkan)
~~~

分发时保留 `libfrayxel_vk.so.0` 及其实际指向的版本文件。宿主按自己的目录结构配置动态库搜索路径。测试程序使用 `$ORIGIN/../lib`。SDK 内置着色器，运行时无需 DXC 或 HLSL 文件。

### 选择接口

| 场景 | 调用方式 |
|---|---|
| 连续原帧、固定倍率 | 用 `fxGetRealtimeApiVulkan(FXRT_ABI_V2, &api)` 获取接口表，调用 `api.record`。倍率为 2～6，`outputMask` 的第 i 位对应时刻 (i+1)/倍率。掩码为零只更新历史。 |
| 一次指定 1～5 个时刻 | 检查 `FXRT_CAP_PHASES`，用 `fxRecordPhasesVulkan`。倍率和掩码清零，时刻在 (0,1) 内严格递增。 |
| 一次估计、多次合成 | 检查 `FXRT_CAP_CACHED_FLOW`，按顺序用 `fxRecordFlowVulkan` 输入两帧。提交后用 `fxRecordComposeVulkan` 按需输出。复用当前帧 ID、尺寸及格式，`current` 为空，时间戳和标志为零。新输入或重置会替换或清除缓存。 |
| 宿主已有两张输入图 | 用 `fxCreateVulkan` 或 `fxCreateVulkanEx` 创建上下文，调用 `fxRecordVulkan`。此接口自行管理绑定和围栏，详见 `frayxel_vk.h`。 |

实时流使用 `FXRT_FLOW`。标准档用 `FXRT_STANDARD`，平衡档用 `FXRT_BALANCED` 并检查 `FXRT_CAP_BALANCED`，示例中的性能档用 `FXRT_PERFORMANCE` 和 `FXRT_HALF_FLOW`。实时流不接受模型权重或像素画选项。

### 设备与同步

1. 用 Vulkan 1.1 或更新版本，启用 `shaderStorageImageWriteWithoutFormat`。设备需支持 16×16 工作组、RG16F 和 RGBA16F 存储图像、采样及线性过滤，512 字节步长须满足常量缓冲区对齐。所有带 `structSize` 的结构体先清零并设置大小。先调用 `getCaps`，创建流后用 `queryFormat` 检查输入和输出。
2. 实时流使用同一设备和有序计算队列，在渲染通道外录制。输入需要 `SAMPLED | TRANSFER_SRC`，布局为 `SHADER_READ_ONLY_OPTIMAL`。输出需要 `STORAGE`，布局为 `GENERAL`。仅选中的输出槽提供图像，互不别名。外部屏障、队列所有权和后续读同步由宿主负责。
3. `FXRT_OK`、`FXRT_WARMUP`、`FXRT_HISTORY_ONLY` 均需提交。首帧或重置后先预热，以 `validMask` 确认哪些输出有效。队列提交成功后调用 `submitted` 并传入覆盖本次工作的围栏。若放弃尚未提交的录制，丢弃命令缓冲并调用 `cancel`。`FXRT_NOT_READY` 表示此次没有录制。
4. 槽位为 0～2。`retire` 返回成功后才可复用槽位、围栏和关联资源。启用 `FXRT_TIMING` 且设备支持时，可在回收后调用 `pollTiming` 分别读取光流和合成耗时。全部 GPU 工作结束后再销毁流。
