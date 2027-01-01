# Frayxel 三后端实时接入指南

本指南适用于 Windows x64，使用五输出槽 V2 函数表。SDK 保存上一张原帧并生成中间帧。宿主负责采集、显卡选择、原帧寿命、队列、呈现和设备重建。SDK 不创建窗口或交换链。

| 后端 | DLL | 头文件 | V2 入口 | CMake 目标 |
| --- | --- | --- | --- | --- |
| D3D11 | `frayxel_gpu.dll` | `frayxel_rt_d3d11.h` | `fxGetRealtimeApiD3D11` | `Frayxel::D3D11` |
| D3D12 | `frayxel_d3d12.dll` | `frayxel_rt_d3d12.h` | `fxGetRealtimeApiD3D12` | `Frayxel::D3D12` |
| Vulkan | `frayxel_vk.dll` | `frayxel_rt_vk.h` | `fxGetRealtimeApiVulkan` | `Frayxel::Vulkan` |

Frayxel SDK 采用 [MIT 许可证](../LICENSE)，允许商用和闭源集成。随应用分发 SDK 或其 DLL 时，请将包内的 `LICENSE` 一并附上，或将其全文收录在应用的第三方许可声明中。无需公开修改后的源码。[查看源代码](https://github.com/shiquc/Frayxel-Frame-Generation)

结构体清零，设置 `structSize` 并使用默认对齐。请求 `FXRT_ABI_V2`，检查返回值、表大小、版本及所需函数指针。三个接口共用 `FxRtConfig`、`FxRtCaps`、`FxRtResult`、`FxRtTiming` 与状态码。用 `getCaps` 查询能力，再用 `queryFormat` 检查输入与输出。设备或格式不支持时直通原帧。

## 版本与兼容性扩展

Windows v0.9.1 包含以下扩展。使用 v0.8.1 包的宿主仍可走原来的 V2 路径。所有新增导出都独立于函数表，不改变现有结构大小。动态加载时从创建该流的 DLL 解析函数，检查能力位和函数指针。兼容旧包的宿主不要静态导入可选函数。

### v0.8.2 分发与查询

- MSVC 构建的三个 SDK DLL 默认使用静态 CRT。需要动态 CRT 时配置 `-DFRAYXEL_STATIC_CRT=OFF`。宿主和示例程序自行选择运行库。SDK 返回的字符串由 SDK 持有，流和上下文使用原 DLL 的销毁函数释放。
- D3D11 内嵌路径使用 `FX_SHADER_STANDARD` 或 `FX_SHADER_PERFORMANCE`。只有编译不匹配内嵌源码的外部 HLSL 时，才从系统目录加载 `D3DCompiler_47.dll`。离线打包工具仍需要编译器。
- 三个 DLL 均有文件版本及 `fxGetVersion` 导出，返回值高 8 位为主版本，中间 8 位为次版本，低 16 位为补丁号。缺少导出时版本未知，继续按 ABI 和能力探测。版本查询不能替代 `fxGetRealtimeApi*` 的 ABI 校验。
- `FXRT_CAP_BALANCED` 表示当前设备支持 SDR 平衡档亮度格式。旧 DLL 未报告该位时，可尝试创建平衡档，不支持时回退到标准档。HDR 沿用标准亮度精度。

```cpp
auto getVersion = reinterpret_cast<FxGetVersionFn>(GetProcAddress(module, "fxGetVersion"));
uint32_t version = getVersion ? getVersion() : 0;  // 0.8.2 = 0x00080002
```

### v0.8.3 D3D11 扩展

- 单线程设备需要 D3D11.1 上下文状态接口。SDK 在即时上下文上切换独立状态，提交后恢复宿主状态。所有调用须在设备所属线程串行执行。普通设备仍用延迟上下文。
- `FXRT_CAP_PREPARE` 对应 `fxPrepareD3D11(stream, width, height, inputFormat)`，最后一项为实际 SRV 的 DXGI 格式。创建流后或切换尺寸前调用，预分配工作纹理并加载合成着色器。无有效历史时也准备历史纹理。已有历史时保留原帧，首次新尺寸输入仍需分配历史并返回 `FXRT_WARMUP`。预热不会提交假帧或保证驱动零延迟。
- `FXRT_CAP_SKIP_TIMING` 允许给单次输入的 `flags` 加 `FXRT_SKIP_TIMING`。宿主自己的 disjoint 查询尚未结束时使用，SDK 将跳过该批计时。需由宿主判断查询区间，SDK 不自动探测。
- `FXRT_CAP_SCENE_CUT` 允许在输入的 `flags` 加 `FXRT_READ_SCENE_CUT`。用 `FxRtSceneCut11 cut{sizeof(cut)}` 调用 `fxPollSceneCutD3D11(stream, &cut)`。返回 `FXRT_OK` 时按 `previousId/currentId` 关联 `sceneCut`。返回 `FXRT_NOT_READY` 时待后续帧再查，不能当成未转场。仅生成批次产生样本，按顺序最多缓存八条，满时跳过新样本。普通提交不创建或复制回读纹理。历史重置不清空待取样本，建议帧号保持唯一。

### v0.8.3 D3D12 视图格式

设备报告 `FXRT_CAP_TYPED_VIEWS` 时，可以使用 `fxRecordViewsD3D12(stream, &input, inputFormat, outputFormat, phases, &result)`。两个格式必须是明确的 DXGI 视图格式。固定倍率时 `phases` 传空，指定时刻时按[任意时刻插帧](#任意时刻插帧)设置输入。原 `record` 的类型限制、提交、取消、围栏及资源状态约定保持不变。

例如 `R8G8B8A8_TYPELESS` 输入和输出均传 `DXGI_FORMAT_R8G8B8A8_UNORM`。还支持 BGRA8、RGB10A2、RGBA16 对应的类型族。RGBA16 需明确选 UNORM 或 FLOAT，BGRA8 输入仍须输出 RGBA8。类型族、流的颜色编码或输出格式不匹配时拒绝提交。先用 `queryFormat` 查询有类型的视图格式。

## 按需合成

从 v0.9.0 起提供以下独立导出。检查 `FXRT_CAP_CACHED_FLOW` 和同一 DLL 的两个函数指针。适用于 `FXRT_FLOW` 的标准、平衡和性能档，可用 SDR、scRGB 或 HDR10 PQ。模型和像素模式、D3D12 需要显式视图的无类型资源继续用原有入口。原 V2 表、批量接口、零掩码和零时刻数的历史更新语义保持不变。

| 后端 | 提交新原帧并估计光流 | 只对缓存帧对合成 |
|---|---|---|
| D3D11 | `fxSubmitFlowD3D11` | `fxSubmitComposeD3D11` |
| D3D12 | `fxRecordFlowD3D12` | `fxRecordComposeD3D12` |
| Vulkan | `fxRecordFlowVulkan` | `fxRecordComposeVulkan` |

1. 每来一张原帧，向 Flow 传 `current`、唯一的 `frameId` 和可选的 `timestampNs`，倍率、掩码和输出全部清零。首帧、重置、尺寸或格式变化、非零时间戳未递增时返回 `FXRT_WARMUP`，只保存当前原帧。其余成功调用返回 `FXRT_OK`，结果包含上一帧和当前帧的 ID，`validMask` 为零。
2. 每次需要输出时，向 Compose 传同一 `frameId`、空 `current`、零时间戳和零标志。第四个参数是结果指针。第三个参数传空时用 2×～6× 和非零掩码选时刻。第三个参数传 `FxRtPhases` 时倍率、掩码清零，按[任意时刻插帧](#任意时刻插帧)提供 1～5 个时刻。一次请求内时刻递增，跨请求可以跳过、补算或重复。合成不会推进历史。
3. 每条流只缓存最近一对原帧与最终双向光流。没有可用帧对时返回 `FXRT_NOT_READY`，帧号不匹配返回 `FXRT_INVALID`。下一张成功提交的原帧会替换或清除缓存，包括批量输入和仅更新历史的调用。`reset` 清除缓存。每次只消费本次 `validMask` 标记的输出。

以下 D3D11 示例假定宿主已经创建流并解析入口。原帧 A、B 到达时各调用一次 `push`。B 返回 `FXRT_OK` 后，宿主可在不同呈现周期分别调用 `composeAt`。同一时刻的输出槽可以在上一次使用完成后复用。

~~~cpp
auto push = [&](ID3D11ShaderResourceView* current, uint64_t id) {
    FxRtInput11 in{sizeof(in)};
    in.current = current;
    in.frameId = id;
    FxRtResult r{sizeof(r)};
    return fxSubmitFlowD3D11(stream, &in, &r);
};
auto composeAt = [&](uint64_t id, float time, ID3D11UnorderedAccessView* dst) {
    FxRtInput11 in{sizeof(in)};
    in.frameId = id;
    in.outputs[0] = dst;
    FxRtPhases phases{1, {time}};
    FxRtResult r{sizeof(r)};
    return fxSubmitComposeD3D11(stream, &in, &phases, &r);
};
~~~

自适应调度时，宿主把目标呈现时间映射到原帧时间轴，按 `(目标时间 - A时间) / (B时间 - A时间)` 得到时刻。只请求仍有显示机会且处于开区间 (0, 1) 的输出。需要的时刻已经确定时，优先一次提交，让对称时刻共用一次合成调度。

### 缓存寿命和同步

- 输入和输出归宿主。SDK 在 GPU 上交替使用两张快照，比单历史批量路径多一张原帧，1080p RGBA8 约 7.91 MiB，未计对齐。重复合成直接读取快照和光流，无需宿主保留原始像素或提交运动矢量。D3D12、Vulkan 的 `imageBytes` 包含这些资源，合成槽只需独立的常量和描述符。
- D3D11 在同一即时上下文按提交顺序执行，后续可按序覆写宿主输入。有缓存时跨尺寸 `fxPrepareD3D11` 返回 `FXRT_NOT_READY`。可直接提交新尺寸原帧，或在放弃旧帧对后先重置再预热。Flow 可请求切镜回读，Compose 只支持可选的 `FXRT_SKIP_TIMING`。
- D3D12 和 Vulkan 的每次 Flow 或 Compose 都按[命令录制规则](#每帧调用顺序)选择空闲槽，填写命令对象。Vulkan 每次都填写相同的宽、高、输入格式。成功录制后在同一队列入队并调用 `submitted`，丢弃录制则调用 `cancel`，保留之前已提交的帧对。Flow 经确认后可立即用其他空闲槽录制 Compose，无需先等 Flow 的围栏。每次提交各自保留宿主资源至 `retire` 成功。旧帧对失效后，仍在途的命令会继续持有它们所需的内部资源。
- 启用 `FXRT_TIMING` 后，Flow 的 `fusionMs` 和 Compose 的 `flowMs` 为零。预热不产生样本。多次请求相同帧对时，按提交顺序（D3D11）或回收顺序（D3D12、Vulkan）和掩码关联样本。

## 任意时刻插帧

从 v0.7.5 起，三个后端各提供一个独立导出，原 V2 函数表和输入结构大小不变。使用同一条实时流，可逐批切换固定倍率和指定时刻。标准、平衡和性能档均支持纯光流 SDR、scRGB 和 HDR10 PQ。D3D11 的模型与像素画模式不支持该扩展。原双帧、CPU 图片和命令行入口继续使用固定倍率。

| 后端 | 独立导出 | 动态加载函数类型 |
| --- | --- | --- |
| D3D11 | `fxSubmitPhasesD3D11` | `FxRtSubmitPhases11Fn` |
| D3D12 | `fxRecordPhasesD3D12` | `FxRtRecordPhases12Fn` |
| Vulkan | `fxRecordPhasesVulkan` | `FxRtRecordPhasesVkFn` |

动态加载时检查 `caps.flags & FXRT_CAP_PHASES` 并从创建流的同一个 DLL 解析导出。任一项缺失就按旧版 V2 使用固定倍率或直通原帧。直接链接新导出时需搭配新版导入库和 DLL。包内示例在第 3 次提交时演示下列请求，其余批次继续使用原接口。

```cpp
// D3D11，已有纯光流 stream，并已提交上一帧 A。当前输入为 B。
FxRtInput11 in{sizeof(in)};
in.current = currentSRV;
in.frameId = currentId;
in.timestampNs = currentTimeNs;
FxRtPhases phases{3, {0.18f, 0.47f, 0.76f}};
for (uint32_t j = 0; j < phases.count; ++j) in.outputs[j] = targets[j];
FxRtResult result{sizeof(result)};
int rc = fxSubmitPhasesD3D11(stream, &in, &phases, &result);
```

- `times[i]` 为从 A 到 B 的归一化时间。必须有限、严格递增、位于开区间 (0, 1)。0 和 1 是宿主已有的原帧。最多五项，`count` 为 0 时仅更新历史。调用返回后即可复用时间数组。
- 新入口将 `multiplier` 和 `outputMask` 都留为 0。按时间顺序紧凑填写前 `count` 个互不重叠的输出，其余置空。若只要 37.5% 一张，传 `FxRtPhases{1, {0.375f}}` 和 `outputs[0]`。成功后第 i 位对应 `times[i]`，示例的 `validMask` 为 7。预热和仅更新历史时为 0。无效请求不会推进历史。
- 一对输入只计算一次光流。首尾配对合成，奇数张时单独生成中间槽。等分时间表自动复用固定倍率路径。硬切时每个时刻独立选择较近原帧，恰好 50% 取 A。
- D3D12 与 Vulkan 沿用 `slot`、命令列表或命令缓冲，记录后照常执行 `submitted` 和 `retire`。放弃尚未提交的录制用 `cancel`。每批只调用一个入口，避免重复更新历史。
- 宿主将显示目标映射到与原帧相同的内容时间轴，用 `t = (目标时刻 - A时刻) / (B时刻 - A时刻)` 计算请求。先用整数时间戳求差，再转为浮点，检查舍入后的边界和重复值。每批需要等到 B 可用，宿主应预留计算和呈现时间。SDK 不决定目标刷新率，不自动限帧或调度显示。

## HDR 接入

v0.7.4 沿用五槽 V2 的结构布局。默认按 SDR 处理，包括未指定编码的 FP16 和 RGB10A2。宿主应根据采集源的实际编码选择模式。两帧和所有输出使用同一种编码与格式。输入 alpha 被忽略，输出不透明。

| 输入编码 | `FxRtConfig.options` | `getCaps` 所需标志 | DXGI 格式 | Vulkan 格式 |
| --- | --- | --- | --- | --- |
| 线性 scRGB，Rec.709 原色 | `FXRT_SCRGB` | `FXRT_CAP_SCRGB` | `R16G16B16A16_FLOAT` | `R16G16B16A16_SFLOAT` |
| HDR10，全范围 ST 2084 PQ，BT.2020 原色 | `FXRT_HDR10_PQ` | `FXRT_CAP_HDR10_PQ` | `R10G10B10A2_UNORM` | `A2B10G10R10_UNORM_PACK32` |

以下代码用于已确认是 scRGB 的原帧。使用 HDR10 时将能力位和选项同时换成上表对应项。

```cpp
// 在 getCaps 成功后、create 前执行。配置的其余字段沿用现有档位。
if (!(caps.flags & FXRT_CAP_SCRGB)) return FXRT_UNSUPPORTED;
config.options |= FXRT_SCRGB;

// create 成功后用实际输入格式查询。失败时由宿主停止生成并保留原帧。
uint32_t flags = 0;
int status = api.queryFormat(stream, format, &flags);
if (status != FXRT_OK) return status;
constexpr uint32_t required = FX_FORMAT_INPUT | FX_FORMAT_OUTPUT;
if ((flags & required) != required) return FXRT_UNSUPPORTED;
```

- 两个 HDR 位互斥。仅支持内置纯光流，标准档、平衡档和性能档都可用 2×～6× 和按需输出。模型权重、像素模式和自定义着色器不支持 HDR。CPU 图像接口、Python 图片处理和 PNG 命令行仍使用 8 位 SDR。
- 颜色编码改变时，等待在途工作完成后销毁旧流并重新创建，首帧预热。即使纹理格式未变也需重建。旧 V2 DLL 没有 HDR 能力位，宿主应直通原帧或自行转换。
- 双帧接口使用 `fxCreateD3D11Ex(shader, device, color)`。D3D12 与 Vulkan 使用 `fxCreateD3D12Ex`、`fxCreateVulkanEx`，在各自预算版参数后追加 `color`，权重传空，预算为 0 表示不限。这里传 `FX_COLOR_SCRGB` 或 `FX_COLOR_HDR10_PQ`，与实时选项的位值不同。原创建函数保持 SDR。
- scRGB 按 [Windows Advanced Color](https://learn.microsoft.com/en-us/windows/win32/direct3darticles/high-dynamic-range) 的线性标度处理，1.0 对应 80 cd/m²。运动与转场判断使用压缩亮度，合成保留负分量和超过 1 的高光。HDR10 使用 [BT.2100](https://www.itu.int/rec/R-REC-BT.2100/en) 的 PQ 曲线。亮度搜索使用 PQ 码值加权，空间双线性采样也在原编码中完成，采样结果在线性光下进行时间混合与遮挡修复，再编码为 PQ。
- 宿主负责采集、显示能力判断、交换链颜色空间、元数据和色调映射。DXGI 的 scRGB 对应 `DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709`，HDR10 对应 `DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020`。Vulkan 呈现需选用设备支持且与内容匹配的颜色空间。SDK 不自动打开系统 HDR，不还原已裁剪的 SDR 内容，不处理 HLG、限幅视频或 YUV。

## 从 V1 迁移到 V2

三个后端保留导出名和类型名，实时输入结构的 `outputs` 从 3 个元素增加到 `FX_MAX_OUTPUTS`（5）。同步更新头文件、导入库和 DLL，改用 `FXRT_ABI_V2`（0x00020000），重新编译宿主。手写绑定需调整结构大小、数组长度和对齐。新 DLL 拒绝 V1 请求，返回 `FXRT_ABI_MISMATCH`。不升级的实时宿主请继续使用 v0.7.2。非实时双帧函数保持原签名。

纯光流的 `maxFlowMultiplier` 为 6。D3D11 实时模型仍限 2×。选择 5× 时可用掩码 15，6× 时可用 31。仅为选中的时刻提供互不重叠的输出纹理，其余槽清零，包括倍率范围之外的槽。按 `validMask` 消费结果，不能将稀疏输出重新均分。D3D12 和 Vulkan 的 `FXRT_SLOT_COUNT` 仍为 3，表示最多三个在途资源槽。

每批只估计一次光流。内置着色器把两个对称时刻放进一次合成调度。5× 全选用两次调度，6× 全选另加一次中点调度。按 RGBA8 计算，6× 比 4× 每批多两张输出纹理，1080p 约多 15.8 MiB，1440p 约多 28.1 MiB，未计驱动对齐。根据宿主的显示预算设置倍率，赶不上时可减少输出或只更新历史。

## 遮挡边缘取色

自 v0.7.2 起，遮挡边缘取色在 D3D11、D3D12 和 Vulkan 标准版的纯光流合成中默认启用。两条运动轨迹给出的颜色不同时，如果提供替换颜色的轨迹偏离目标像素，且两帧同位置颜色和轨迹两端颜色都不够接近，SDK 会降低替换力度。这样能减少一部分多余轮廓。细小前景、指间空隙和只在一帧可见的背景仍可能丢失细节。

此优化无需额外配置。D3D11 使用外部 HLSL 时请同步更新源码。性能版按下文的组合配置保持原有合成路径。

## 彩色 HUD 保护

D3D11、D3D12 和 Vulkan 的标准档和平衡档在全分辨率纯光流合成中默认保护固定的亮色准星、血条和文字笔画，覆盖 2×～6×，无需宿主传入遮罩。

v0.8.4 在 SDR 下加强固定轮廓保护，适用于固定倍率及自定义时刻。当两端同位置颜色接近、合成结果偏离且双向运动都难以解释该颜色时，检查上下左右的颜色稳定性和边缘方向，按可信度恢复笔画。v0.9.2 源码将此保护扩展到 HDR，在线性光下检查颜色变化，降低把移动高光判为固定文字的风险。

半透明格子内部、淡入淡出和移动标记仍可能出现残影。快速横移时，重复纹理也可能被误判为固定轮廓。见[实录与性能回归](benchmarks/hud084/)。

## 自动转场检测

dev13 起，三个后端的内置着色器默认检测硬切。沿用现有接口和配置即可。D3D11 建议使用内置着色器标识符，加载内容不同的外置 HLSL 会走自定义路径，无法启用此功能。

检测到硬切时，GPU 跳过运动匹配，按时间选取较近的原帧，正中间沿用前帧 A。输入为 A、B 时，2× 生成 A，3× 生成 A、B，4× 生成 A、A、B，5× 生成 A、A、B、B，6× 生成 A、A、A、B、B。各输出保持原有时间位置与不透明 Alpha。只请求部分输出时，选择规则不变。下一对仍以 B 为历史帧。

检测每对输入执行一次，计入 `flowMs`。每个工作槽增加一张 1×1 的内部纹理，实际显存占用受设备对齐影响。若限制了临时显存预算，升级后请复核用量。默认无需 CPU 回读，`validMask` 仍表示已提交的输出。D3D11 可通过上面的可选扩展异步查询。

检测依据亮度分布、变化范围和色彩差异。全屏闪光或强烈变色可能触发回退，颜色和布局接近的硬切、渐变与叠化可能漏检。已知跳转、换源或长时间暂停后，仍建议显式重置历史。

## 快速横移

dev19 起，三个后端的内置标准版在全分辨率纯光流达到六层金字塔时自动使用带方向检查的宽搜索，覆盖常见的 720p、1080p 和 1440p。2×～6× 共用同一规则。宿主沿用标准版配置即可。匹配误差较大的区域才尝试远距离位移，支持同一方向的结果不足时沿用局部搜索。快速反向或重复纹理仍可能误配。

性能版和半分辨率光流默认沿用局部搜索。三个后端的 V2 流都可以通过 `FXRT_WIDE_MOTION` 显式启用宽搜索。D3D11 传统上下文可调用 `fxSetWideMotion(context, 0)` 强制使用局部搜索。使用 `-DFRAYXEL_AUTO_PAN=OFF` 重新构建可恢复 dev13 的默认搜索和旧宽搜索参数。无需新增用户界面设置。

## 合成档位

宿主界面提供一个 **合成档位** 设置，默认选择 **标准**。三档都使用 `FXRT_FLOW`，支持固定 2×～6×、按需输出和自定义插帧时刻。倍率、自适应目标帧率和缓冲沿用宿主的通用设置。

| 档位 | 界面说明 | 运动搜索 | `shaderVariant` | `options` 基础值 |
| --- | --- | --- | --- | --- |
| 标准（默认） | 优先保证画面质量 | 8 候选，全分辨率光流 | `FXRT_STANDARD` (0) | `0` |
| 平衡 | 减少 SDR 亮度读写 | 8 候选，全分辨率光流 | `FXRT_BALANCED` (2) | `0` |
| 性能 | 降低 GPU 开销 | 4 候选，半分辨率光流 | `FXRT_PERFORMANCE` (1) | `FXRT_HALF_FLOW` |

v0.9.2 源码在 Windows D3D11、D3D12 和 Vulkan 的内置纯光流中默认启用以下改进。三项可单独关闭，保持 V2 配置和 ABI，无需模型文件。Windows v0.9.1 正式包未变。

| 构建对照开关 | 作用范围 |
| --- | --- |
| `-DFRAYXEL_RANKED_FLOW=OFF` | 关闭 SDR 和 HDR 的[分档光流与新合成](../experiments/ranked_flow_win/SYNC.md)。标准档和平衡档补搜粗层，按固定公式排序并检查出屏和双向一致性。性能档保留原搜索。三档都在半分辨率层平滑光流并调整合成采样与回退权重。 |
| `-DFRAYXEL_LINE_FLOW=OFF` | 关闭 SDR 和 HDR 标准档、平衡档的[栏杆校正](../experiments/film_line_flow_win/bands/BALANCED.md)。在估计结束后执行，无可信匹配时保留原向量。 |
| `-DFRAYXEL_HDR_EDGES=OFF` | 关闭标准档和平衡档新增的 HDR 固定轮廓保护和画面边缘修正。后者仅处理短边至少 192 像素的画面外侧 80 像素，在压缩对比度下判断可信度，在线性光下限制亮度改变量，保留 scRGB 负值与高光。SDR 保持原保护。 |

每对输入只修正一次运动网格，固定 2× 至 6×、按需输出及自定义时刻共用结果。小尺寸输入跳过缺少对应层级的步骤。像素画、模型和自定义着色器不参与新增的运动网格修正。D3D12 和 Vulkan 的在途工作槽会增加临时纹理，设置显存上限的宿主应复核 `imageBytes` 和切换尺寸时的峰值。

平衡档从 v0.8.0 起支持 D3D11、D3D12 和 Vulkan。启用时请同步更新 V2 头文件和 DLL。旧档位的数值保持不变，界面应显式映射枚举值。若宿主允许加载旧版 V2 DLL，创建平衡档时旧版会返回 `FXRT_INVALID`，可用标准档重试。

标准档沿用 FP32 运算和 FP16 中间存储。平衡档与性能档在 SDR 下用 UNORM8 存储最细两层搜索亮度，同时保留独立的 FP16 亮度供粗层使用。平衡档的两层为原尺寸和 1/2 尺寸，性能档的两层为 1/2 和 1/4 尺寸。尺寸比例按宽、高分别计算，奇数向上取整。光流向量和合成精度不变，生成帧保持原尺寸。细节匹配可能有小幅变化。

- 平衡档要求 `lumaMode = 0`，不能叠加 `FXRT_HALF_FLOW`、`FXRT_PIXEL_ART` 或模型模式。设备不支持 R8G8_UNORM 读写时，创建 SDR 平衡档流返回 `FXRT_UNSUPPORTED`，宿主可改用标准档。
- v0.8.1 的性能档沿用 `FXRT_PERFORMANCE` 和 `FXRT_HALF_FLOW` 的组合，`lumaMode` 保持为 0。既有 V2 宿主更新 DLL 即可使用。单独设置 `FXRT_PERFORMANCE` 仍只改变搜索。设备缺少所需的 R8G8_UNORM 读写能力时，性能档自动沿用原 FP16 亮度路径。D3D11 显式指定非零 `lumaMode` 或像素画时仍沿用原设置。
- 指定 `FXRT_HDR10_PQ` 或 `FXRT_SCRGB` 时不启用新亮度优化。输入短边小于 79 像素时，性能档保留原精度。短边小于 40 像素时，半分辨率选项不生效，平衡档也沿用标准路径。旧双帧接口及离线工具的精度开关不变。

```cpp
// 按界面顺序映射。modeIndex 为 0、1、2，越界时使用标准档。
constexpr uint32_t modes[] = {FXRT_STANDARD, FXRT_BALANCED, FXRT_PERFORMANCE};
FxRtConfig config{};
config.structSize = sizeof(config);
config.algorithm = FXRT_FLOW;
config.shaderVariant = static_cast<uint32_t>(modeIndex) < 3 ? modes[modeIndex] : FXRT_STANDARD;
if (config.shaderVariant == FXRT_PERFORMANCE) config.options |= FXRT_HALF_FLOW;
if (collectTiming && (caps.flags & FXRT_CAP_TIMING)) config.options |= FXRT_TIMING;
```

切换档位时用新配置重建流，首帧直通。三档均无需加载或分发 `motion.json`，也无需额外提供亮度精度开关。

迁移旧配置时保留原来的标准版或性能版选择，包括原先使用 AI 融合的配置。忽略旧的独立半分辨率开关。没有有效档位时使用标准版。只保存合成档位，避免旧开关覆盖新配置。

## 验证开发包

从解压后的 SDK 根目录执行以下命令。需要 MSVC、Windows SDK 和 CMake 3.20 或更新版本。

```powershell
cmake -S samples/realtime_d3d11 -B sample-build -A x64 "-DCMAKE_PREFIX_PATH=$PWD"
cmake --build sample-build --config Release
.\sample-build\Release\realtime.exe
```

示例反复更新同一张 GPU 输入纹理，模拟九次原帧提交，打印十六张生成帧和九张原帧的顺序。它不执行屏幕呈现。默认以确定的 EXE 目录动态加载 DLL。只有 EXE 时应打印九张原帧并正常退出。将 `-DFRAYXEL_DYNAMIC=OFF` 传给 CMake 可验证直接链接。

- 动态方式使用 `find_package(Frayxel CONFIG REQUIRED)` 和 `target_link_libraries(GameFrame PRIVATE Frayxel::Headers)`。用 `$<TARGET_FILE:Frayxel::D3D11>` 把 DLL 复制到程序目录。加载和卸载顺序见同包的 `samples/realtime_d3d11/main.cpp`。运行时只需要 DLL 和相应的 MSVC x64 运行库。固定使用经过验证的一整套 SDK，校验清单中的 SHA256。
- 直接链接使用 `Frayxel::D3D11`，分发时必须附带 DLL。已有双帧调用者可以继续使用 `frayxel.h`。
- 接入 Qt 时建议先包含图形 API 和 SDK 头文件。若使用 `GetProcAddress`，导出名为 `fxGetRealtimeApiD3D11`。必须验证返回值、ABI 版本、函数表大小和所需函数指针。结构体清零后填 `structSize`。当前接受 V2 和至少 V2 大小的结构，忽略尾部扩展。请保持默认结构体对齐。

## D3D12 和 Vulkan 的命令录制

从 SDK 根目录独立构建示例。Vulkan 需要开发机上的 Vulkan 头文件和导入库，运行时需要显卡驱动提供 Vulkan 加载器。使用随包 DLL 无需 DXC。

~~~powershell
cmake -S samples/realtime_native -B demo12 -A x64 "-DCMAKE_PREFIX_PATH=$PWD" -DFRAYXEL_BACKEND=D3D12
cmake --build demo12 --config Release
.\demo12\Release\realtime.exe 0
cmake -S samples/realtime_native -B demo-vk -A x64 "-DCMAKE_PREFIX_PATH=$PWD" -DFRAYXEL_BACKEND=Vulkan
cmake --build demo-vk --config Release
.\demo-vk\Release\realtime.exe 0
~~~

单组件安装时只执行对应的一组命令。`find_package(Frayxel CONFIG REQUIRED COMPONENTS Vulkan)` 会检查该后端是否已安装。Vulkan 宿主还需 `find_package(Vulkan REQUIRED)` 并链接 `Vulkan::Vulkan`。两个示例默认动态加载，使用 `-DFRAYXEL_DYNAMIC=OFF` 验证直接链接。示例为便于阅读逐帧同步，实际宿主应轮换资源槽并异步回收。

### 创建和资源约定

- D3D12 使用支持 SM 6.0 的设备。将同一个 DIRECT 或 COMPUTE 队列传给 `getCaps` 和 `create`，提供类型匹配的开放命令列表。输入为 `NON_PIXEL_SHADER_RESOURCE`，输出为支持 UAV 的 `UNORDERED_ACCESS`。宿主负责前后依赖和必要的 UAV 屏障，随后重新绑定描述符堆、根签名、参数和 PSO。
- Vulkan 1.1 以上，在逻辑设备启用 `shaderStorageImageWriteWithoutFormat`。传入物理设备、逻辑设备和支持 compute 的队列族索引。宿主保证尺寸、格式、设备与实际图像一致。使用 optimal tiling，输入具有 `SAMPLED | TRANSFER_SRC` 用途，布局为 `SHADER_READ_ONLY_OPTIMAL`。输出具有 `STORAGE` 用途，布局为 `GENERAL`。宿主在调用前完成外部写入到计算读取的同步、布局变换和队列所有权转移，调用后为输出读取或重用设置依赖，重新绑定计算管线与描述符。
- 两后端均在渲染通道外录制，返回时恢复输入状态或布局，输出状态或布局保持不变。每个源使用一个流，在同一条队列串行提交，单层、单 mip、单采样。多个命令间不得无序改写输入和输出。需要显示原帧时，宿主自己保留原帧到显示完成。
- 创建时使用纯光流、默认亮度精度，可选 `FXRT_HALF_FLOW`、`FXRT_WIDE_MOTION`、`FXRT_TIMING` 和一种 HDR 编码。模型和像素模式只在 D3D11 实时接口提供。原生 `create` 的 `imageBudgetBytes` 为历史图像和临时图像分配上限，0 表示不限。`imageBytes` 统计当前占用，含对齐、尚未回收的旧尺寸及录制中的新历史，不含宿主资源、管线、查询和常量缓冲。超限时本次录制失败，保留已提交历史。
- Vulkan 实时 SDR 流可选 `FXRT_BGRA_OUTPUT`。先检查 `getCaps` 返回的 `FXRT_CAP_BGRA_OUTPUT`，再在创建流时设置选项。启用后，BGRA8 UNORM 输入必须配同格式输出，宿主可省去逐帧转换。其他 SDR 输入仍按原格式输出。未启用时，BGRA8 输入仍配 RGBA8 输出。
- SDK 通过 Vulkan 1.3 或 `VK_KHR_format_feature_flags2` 检查 BGRA8 的采样、传输、存储和无格式写入能力。无法确认时不报告该能力。启用后，`queryFormat` 对 BGRA8 返回输入和输出标志，输出图像仍需 `STORAGE` 用途和 `GENERAL` 布局。缺少该能力或使用 D3D11、D3D12 时，请求此选项返回 `FXRT_UNSUPPORTED`。Vulkan 下与任一 HDR 编码同时设置返回 `FXRT_INVALID`。

### 每帧调用顺序

1. 选择已回收的 `slot`（0 至 2），填写 `commands`、`current`、帧号、时间戳、倍率和输出。资源槽号与 `outputMask` 的相位槽互相独立。Vulkan 还需填宽、高和输入格式。首帧、尺寸或格式变化、非零时间戳倒退或重复、显式重置后，返回 `FXRT_WARMUP`。零掩码返回 `FXRT_HISTORY_ONLY`，仍更新历史。两者均须提交快照。
2. 调用 `record`。只有 `FXRT_OK`、`FXRT_WARMUP`、`FXRT_HISTORY_ONLY` 表示录制成功。此时仅有一个待确认帧。`FXRT_NOT_READY` 表示尚有未确认录制或槽未回收，没有写入命令。负值表示失败，立即复制 `lastError()`，跳过生成。长时间中断后使用 `reset` 或下一帧的 `FXRT_RESET_BEFORE`。
3. 实际入队后立即调用 `submitted`，传入同一槽及覆盖本次执行的完成栅栏。D3D12 使用非零递增值，Vulkan 每个在途槽独占一个未重置的栅栏。此时才推进历史。录制后决定丢弃时，先废弃命令再 `cancel`。禁止重放、取消已提交命令或把确认失败当作未执行。确认参数有误时保留所有资源并修正后重试。
4. 只消费 `validMask` 指定的结果，按时间顺序呈现，迟到时丢弃生成帧。对在途槽轮询 `retire`，返回 `FXRT_NOT_READY` 时保留资源并继续其他工作。返回成功后才可重用槽、释放对应资源或重置栅栏。所有工作结束后销毁流，再卸载 DLL 和设备。
5. `pollTiming` 按回收顺序返回光流和合成毫秒数，最多缓存八条，队列满时跳过新样本。时间戳不可用或未启用时返回 `FXRT_UNSUPPORTED`，生成仍可继续。Vulkan 按队列有效位宽处理时间戳回绕，使用设备报告的周期换算。计时不含历史复制和宿主呈现。

## D3D11 和 GameFrame 对接顺序

1. 在 `src/common/types.h` 的 `FrameGenerationModel` 新增独立值，保留原编号。在控制器、配置读写、QML 及 `FramePlayback` 工厂中注册。新建继承 `FrameInterpolator` 的适配器。要启用零队列低延迟策略，需同步检查 `lowLatencyOpticalFlow()` 及相关调度分支。
2. 在拥有即时上下文的线程，给每个视频源创建一个流。传入 `graphics.device.Get()`，旧版 DLL 需要禁用 `D3D11_CREATE_DEVICE_SINGLETHREADED`，v0.8.3 可先用 `getCaps` 验证单线程设备。所有操作串行执行。用 `getCaps` 确认支持 `FXRT_CAP_FLOW`，按上方合成档位填写配置，调用 `create` 创建流，再用 `queryFormat` 验证输入输出格式。
3. 用 `GpuFrame.view.Get()` 作为 `current`，本地递增 `frameId`。若适配器没有采集时间戳，填 0 并沿用 `FramePlayback` 的重置逻辑。提供时间时应使用同源、递增的纳秒值，连续两个非零时间戳停止递增会重新预热。帧号仅作标识。跳转、暂停恢复、长间隔时调用 `reset` 或设置 `FXRT_RESET_BEFORE`。切换设备须销毁重建。
4. 使用 `d3d::ComputeTexture` 备好带 SRV 和 UAV 的独立输出，最多五张。按下表填写输入。成功时按槽号递增将相应 SRV 交给 `InterpolatedFrames.generated`，原帧 B 放在 `real`。每个批次都保留原帧。预热或仅更新历史时生成数为零。宿主若已提前调用 reset 并跳过提交，下次会预热。
5. 在宿主释放或改写输入前提交。SDK 会在同一即时上下文内先读取历史 A 和当前 B，再复制 B 覆盖私有历史。宿主需另行保证待呈现的 B 一直有效，必要时用 `d3d::CopyTexture` 留存。按在途批次数分配输出池，避免覆盖尚未消费的生成帧。提交成功只表示命令已排队。
6. 退出时先停止提交，销毁流，再释放 DLL。设备失效时废弃所有相关资源并由宿主重建设备。缺 DLL、ABI 不符或持续失败时停用 Frayxel，保留宿主的原帧路径。

| submit 的生成张数 | multiplier | outputMask | 中间帧时刻 |
| --- | --- | --- | --- |
| 0 | 2 | 0 | 只更新历史 |
| 1 | 2 | 1 | 1/2 |
| 2 | 3 | 3 | 1/3、2/3 |
| 3 | 4 | 7 | 1/4、1/2、3/4 |
| 4 | 5 | 15 | 1/5、2/5、3/5、4/5 |
| 5 | 6 | 31 | 1/6、2/6、3/6、4/6、5/6 |

槽 i 对应 (i+1)/multiplier，未选槽必须传空。6× 的掩码 10 只生成 2/6 和 4/6，写入 `outputs[1]` 和 `outputs[3]`。GameFrame 的简单批次仅记录张数，首次接入建议用完整批次。引入稀疏生成时，调度器必须保留原时刻。

## 纹理格式

- 两边尺寸至少 32，非数组、单采样、Texture2D 的 mip 0。输出和输入同尺寸、同设备、互不重叠。尺寸或输入视图格式变化会自动预热。每种视图格式分别检查 `FX_FORMAT_INPUT`、`FX_FORMAT_OUTPUT`，原 `FX_SDR_*` 位值保留。查询成功但 flags 为零代表不支持。
- SDR 下，WGC 的 BGRA8 UNORM 输入配 RGBA8 UNORM 输出；Vulkan 流启用 `FXRT_BGRA_OUTPUT` 时输出也可保持 BGRA8 UNORM（见上）。RGBA8、RGB10A2、RGBA16 UNORM、RGBA16 FLOAT 可按实际支持选用。输入颜色编码保持一致，RGB 限于 [0,1]，忽略输入 alpha。HDR 格式见上方 [HDR 接入](#hdr-接入)。sRGB 视图和跨设备资源须由宿主显式转换或直通。

## D3D11 状态与耗时

- `FXRT_OK` 表示成功，submit 只消费 `validMask` 里的本批输出。`FXRT_WARMUP` 表示首帧或历史中断。`FXRT_HISTORY_ONLY` 表示零掩码更新。预热优先。无效请求不改变历史。执行失败使历史失效。禁止呈现上次遗留的生成帧。
- 负值表示错误。立即复制线程本地 `lastError()`。遇到 `FXRT_DEVICE_LOST` 时不能在原设备上继续提交或直通。重复失败时暂停生成并记录原因，避免每帧重试。
- 创建时加 `FXRT_TIMING`，每帧调用 `pollTiming` 直到 `FXRT_NOT_READY`。查询按提交顺序返回两个帧号、掩码、光流与合成毫秒数。八组查询循环使用，满时跳过新测量，丢弃无效时钟样本。重置历史不会丢弃旧计时，可按帧号过滤。无强制 Flush 或同步等待。使用即时上下文的正常提交或 Present 推动 GPU 执行。不要与宿主的 disjoint 查询区间重叠。
- GPU 时间不包括历史快照、采集、CPU 提交、排队和显示等待。集成后分别记录原帧、生成帧、实际呈现帧率、丢帧、GPU P50/P95 和原帧延迟。建议先验证 WGC 2×，再测试锐化、3×/4×、自适应、DXGI 和 OBS。
