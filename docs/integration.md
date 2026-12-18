# Frayxel D3D11 实时接入指南

本包适用于 Windows x64、D3D11 FL 11.0 以上和同设备 SDR 纹理。实时 ABI 为 `FXRT_ABI_V1`。SDK 保存上一张原帧并生成中间帧。宿主负责采集、显卡选择、原帧寿命、队列、呈现和设备重建。SDK 不创建窗口或交换链。D3D12 和 Vulkan 原有接口独立提供。

## 合成档位

Frayxel 在用户界面只提供一个专属设置 **合成档位**，默认选择 **标准版**。倍率、自适应目标帧率和缓冲沿用宿主的通用设置。两个档位都支持固定 2×、3×、4× 和自适应生成。

| 档位 | 界面说明 | 运动搜索 | `shaderVariant` | `options` 基础值 |
| --- | --- | --- | --- | --- |
| 标准版（默认） | 优先保证画面质量 | 8 候选，全分辨率光流 | `FXRT_STANDARD` | `0` |
| 性能版 | 降低 GPU 开销 | 4 候选，半分辨率光流 | `FXRT_PERFORMANCE` | `FXRT_HALF_FLOW` |

两个档位都使用 `FXRT_FLOW`。性能版由宿主同时设置着色器和半分辨率标志，单独设置 `FXRT_PERFORMANCE` 只会减少搜索候选。半分辨率只影响运动估计，生成帧保持原始尺寸。

```cpp
// performance 来自合成档位。collectTiming 由宿主的诊断逻辑决定。
FxRtConfig11 config{};
config.structSize = sizeof(config);
config.algorithm = FXRT_FLOW;
config.shaderVariant = performance ? FXRT_PERFORMANCE : FXRT_STANDARD;
if (performance) config.options |= FXRT_HALF_FLOW;
if (collectTiming && (caps.flags & FXRT_CAP_TIMING)) config.options |= FXRT_TIMING;
```

切换档位时用新配置重建流，首帧直通。两个档位均无需加载或分发 `motion.json`。界面不提供 AI 融合、半分辨率开关、宽运动搜索、像素优化或亮度精度设置。

迁移旧配置时保留原来的标准版或性能版选择，包括原先使用 AI 融合的配置。忽略旧的独立半分辨率开关。没有有效档位时使用标准版。只保存合成档位，避免旧开关覆盖新配置。

## 验证开发包

从解压后的 SDK 根目录执行以下命令。需要 MSVC、Windows SDK 和 CMake 3.20 或更新版本。

```powershell
cmake -S samples/realtime_d3d11 -B sample-build -A x64 "-DCMAKE_PREFIX_PATH=$PWD"
cmake --build sample-build --config Release
.\sample-build\Release\realtime.exe
```

示例反复更新同一张 GPU 输入纹理，模拟七次原帧提交，打印七张生成帧和七张原帧的顺序。它不执行屏幕呈现。默认以确定的 EXE 目录动态加载 DLL。只有 EXE 时应打印七张原帧并正常退出。将 `-DFRAYXEL_DYNAMIC=OFF` 传给 CMake 可验证直接链接。

- 动态方式使用 `find_package(Frayxel CONFIG REQUIRED)` 和 `target_link_libraries(GameFrame PRIVATE Frayxel::Headers)`。用 `$<TARGET_FILE:Frayxel::D3D11>` 把 DLL 复制到程序目录。加载和卸载顺序见同包的 `samples/realtime_d3d11/main.cpp`。运行时只需要 DLL 和相应的 MSVC x64 运行库。固定使用经过验证的一整套 SDK，校验清单中的 SHA256。
- 直接链接使用 `Frayxel::D3D11`，分发时必须附带 DLL。已有双帧调用者可以继续使用 `frayxel.h`。
- 接入 Qt 时建议先包含图形 API 和 SDK 头文件。若使用 `GetProcAddress`，导出名为 `fxGetRealtimeApiD3D11`。必须验证返回值、ABI 版本、函数表大小和所需函数指针。结构体清零后填 `structSize`。当前接受 V1 和至少 V1 大小的结构，忽略尾部扩展。请保持默认结构体对齐。

## GameFrame 对接顺序

1. 在 `src/common/types.h` 的 `FrameGenerationModel` 新增独立值，保留原编号。在控制器、配置读写、QML 及 `FramePlayback` 工厂中注册。新建继承 `FrameInterpolator` 的适配器。要启用零队列低延迟策略，需同步检查 `lowLatencyOpticalFlow()` 及相关调度分支。
2. 在拥有即时上下文的线程，给每个视频源创建一个流。传入 `graphics.device.Get()`，禁用 D3D11_CREATE_DEVICE_SINGLETHREADED，因为内部需录制延迟上下文。所有操作串行执行。用 `getCaps` 确认支持 `FXRT_CAP_FLOW`，按上方合成档位填写配置，调用 `create` 创建流，再用 `queryFormat` 验证输入输出格式。
3. 用 `GpuFrame.view.Get()` 作为 `current`，本地递增 `frameId`。若适配器没有采集时间戳，填 0 并沿用 `FramePlayback` 的重置逻辑。提供时间时应使用同源、递增的纳秒值，连续两个非零时间戳停止递增会重新预热。帧号仅作标识。切镜、跳转、暂停恢复、长间隔由宿主调用 `reset` 或设置 `FXRT_RESET_BEFORE`。切换设备须销毁重建。
4. 使用 `d3d::ComputeTexture` 备好带 SRV 和 UAV 的独立输出，最多三张。按下表填写输入。成功时按槽号递增将相应 SRV 交给 `InterpolatedFrames.generated`，原帧 B 放在 `real`。每个批次都保留原帧。预热或仅更新历史时生成数为零。宿主若已提前调用 reset 并跳过提交，下次会预热。
5. 在宿主释放或改写输入前提交。SDK 会在同一即时上下文内先读取历史 A 和当前 B，再复制 B 覆盖私有历史。宿主需另行保证待呈现的 B 一直有效，必要时用 `d3d::CopyTexture` 留存。按在途批次数分配输出池，避免覆盖尚未消费的生成帧。提交成功只表示命令已排队。
6. 退出时先停止提交，销毁流，再释放 DLL。设备失效时废弃所有相关资源并由宿主重建设备。缺 DLL、ABI 不符或持续失败时停用 Frayxel，保留宿主的原帧路径。

| submit 的生成张数 | multiplier | outputMask | 中间帧时刻 |
| --- | --- | --- | --- |
| 0 | 2 | 0 | 只更新历史 |
| 1 | 2 | 1 | 1/2 |
| 2 | 3 | 3 | 1/3、2/3 |
| 3 | 4 | 7 | 1/4、1/2、3/4 |

槽 i 对应 (i+1)/multiplier，未选槽必须传空。4× 的掩码 6 只生成 1/2 和 3/4。GameFrame 的简单批次仅记录张数，首次接入建议用完整批次。引入稀疏生成时，调度器必须保留原时刻。

## 纹理格式

- 两边尺寸至少 32，非数组、单采样、Texture2D 的 mip 0。输出和输入同尺寸、同设备、互不重叠。尺寸或输入视图格式变化会自动预热。每种视图格式分别检查 `FX_SDR_INPUT`、`FX_SDR_OUTPUT`。查询成功但 flags 为零代表不支持。
- WGC 的 BGRA8 UNORM 输入配 RGBA8 UNORM 输出。RGBA8、RGB10A2、RGBA16 UNORM、RGBA16 FLOAT 可按实际支持选用。输入颜色编码保持一致，RGB 限于 [0,1]，忽略输入 alpha。sRGB 视图、HDR 和跨设备资源须由宿主显式转换或直通。

## 状态与耗时

- `FXRT_OK` 表示成功，submit 只消费 `validMask` 里的本批输出。`FXRT_WARMUP` 表示首帧或历史中断。`FXRT_HISTORY_ONLY` 表示零掩码更新。预热优先。无效请求不改变历史。执行失败使历史失效。禁止呈现上次遗留的生成帧。
- 负值表示错误。立即复制线程本地 `lastError()`。遇到 `FXRT_DEVICE_LOST` 时不能在原设备上继续提交或直通。重复失败时暂停生成并记录原因，避免每帧重试。
- 创建时加 `FXRT_TIMING`，每帧调用 `pollTiming` 直到 `FXRT_NOT_READY`。查询按提交顺序返回两个帧号、掩码、光流与合成毫秒数。八组查询循环使用，满时跳过新测量，丢弃无效时钟样本。重置历史不会丢弃旧计时，可按帧号过滤。无强制 Flush 或同步等待。使用即时上下文的正常提交或 Present 推动 GPU 执行。不要与宿主的 disjoint 查询区间重叠。
- GPU 时间不包括历史快照、采集、CPU 提交、排队和显示等待。集成后分别记录原帧、生成帧、实际呈现帧率、丢帧、GPU P50/P95 和原帧延迟。建议先验证 WGC 2×，再测试锐化、3×/4×、自适应、DXGI 和 OBS。
