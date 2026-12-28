# Frayxel Android Vulkan SDK

本地开发版，算法基于 FXFG v0.9.1。原生 C ABI V2，Android API 29 起，提供 arm64-v8a 和 x86_64。由 C/C++ 宿主管理 Vulkan 实例、设备、队列、图像、采集和呈现。这里没有 Java 包装、界面和安装入口。

本包为本地应用接入版，包含经 K80 Ultra 实测的 Mali 光流优化和自定义中点一致性修正。支持 Android 17 真机与模拟器测试，其他设备请先检查能力并回归验证。

## 接入

将此目录整体放入使用 NDK 的项目。例如放在宿主 CMakeLists.txt 同级的 FrayxelAndroid 下。先创建自己的目标 my_native_host，然后添加以下两行。

~~~cmake
include("${CMAKE_CURRENT_LIST_DIR}/FrayxelAndroid/FrayxelAndroid.cmake")
target_link_libraries(my_native_host PRIVATE Frayxel::Vulkan)
~~~

导入目标按 ANDROID_ABI 选择 jniLibs 里的 .so，并提供 include 和 Vulkan 依赖。宿主 APK 中每个 ABI 只放一份 libfrayxel_vk.so。库内置 SPIR-V，运行时不读取 HLSL 文件。libc++ 静态链接且隐藏内部符号，公开接口仅传 C 数据结构、Vulkan 句柄和不透明指针。流和上下文使用本库的销毁函数，错误字符串无需释放。

## 启动与能力查询

- 使用 Vulkan 1.1 或更新版本。先检查并在创建 VkDevice 时启用 shaderStorageImageWriteWithoutFormat，选取一条计算队列。getCaps 可以查询硬件能力，不能替宿主打开逻辑设备的特性。
- 切镜着色器要求支持 16×16 工作组。内部 RG16F、RGBA16F 纹理需要存储写入、采样和线性过滤。512 字节常量步长必须满足设备对齐。未满足时拒绝创建流。
- 保持默认结构体对齐。清零后设置 structSize。fxGetVersion() 返回算法版本 0x00090001，接口使用 FXRT_ABI_V2。检查所有返回值，再使用相应对象。

~~~cpp
#include <frayxel_rt_vk.h>

// device 由宿主创建。成功后由宿主管理 *stream 的生命周期。
int createBalanced(VkPhysicalDevice gpu, VkDevice device, uint32_t family,
                   FxRtApiVk& api, FxRtStreamVk** stream) {
    api = {};
    api.structSize = sizeof(api);
    int rc = fxGetRealtimeApiVulkan(FXRT_ABI_V2, &api);
    if (rc != FXRT_OK) return rc;
    FxRtCaps caps{sizeof(caps)};
    rc = api.getCaps(gpu, device, family, &caps);
    if (rc != FXRT_OK) return rc;
    if (!(caps.flags & FXRT_CAP_CACHED_FLOW)) return FXRT_UNSUPPORTED;
    FxRtConfig cfg{sizeof(cfg)};
    cfg.algorithm = FXRT_FLOW;
    cfg.shaderVariant = (caps.flags & FXRT_CAP_BALANCED) ? FXRT_BALANCED : FXRT_STANDARD;
    return api.create(gpu, device, family, &cfg, 0, stream);
}
~~~

安卓宿主默认使用平衡档，提供平衡、性能两个选项。平衡档保留全分辨率光流。若设备缺少 RG8 亮度图支持，示例回退到全精度光流。底层仍保留 FXRT_STANDARD，供兼容和回归验证。旧程序将 shaderVariant 置零仍然选择全精度路径。

| 档位 | shaderVariant | options 及条件 |
|---|---|---|
| 平衡 | FXRT_BALANCED | 0，SDR 需要 FXRT_CAP_BALANCED |
| 性能 | FXRT_PERFORMANCE | FXRT_HALF_FLOW |

Vulkan 实时接口使用纯光流。lumaMode、weightCount 为零，weights 为空。可按能力开启 FXRT_TIMING。创建时可传内部图像预算字节数，零表示不限制。imageBytes 只反映 SDK 管理的图像，未包括宿主资源、管线缓存等。

## 录制、提交与回收

1. 用 queryFormat 检查真实设备支持。所有图像必须在同一设备，单层、单 mip、单采样、optimal tiling。输入需要 SAMPLED 和 TRANSFER_SRC，进入时为 SHADER_READ_ONLY_OPTIMAL。各输出需要 STORAGE，进入时为 GENERAL，图像彼此独立。SDK 恢复输入布局。宿主负责同步、所有权和后续读屏障。
2. 按序在同一条队列、渲染通道外录制。每次填入命令缓冲、宽高、格式、slot 和帧号。slot 的范围为 0 到 2。第一个输入返回 FXRT_WARMUP，更新历史也要提交。分辨率、历史或时间戳变化导致重新预热时，按 validMask 消费实际输出。使用非零单调时间戳或统一留零。
3. FXRT_OK、FXRT_WARMUP、FXRT_HISTORY_ONLY 均表示本次有录制。队列成功提交后，调用 api.submitted(stream, slot, fence)。若放弃尚未提交的录制，丢弃命令缓冲并调用 api.cancel。禁止再次执行旧录制。FXRT_NOT_READY 时不提交此次 SDK 工作。
4. api.retire 返回 FXRT_OK 后才复用 slot、围栏或关联资源。保持外部资源有效。计时开启时可在回收后 pollTiming。全部工作完成后销毁流。设备丢失时宿主负责重建。细节见 [V2 头文件](include/frayxel_rt_vk.h)。

### 三种用法

已知输出时刻时，常规 2× 优先一次批量录制，高倍率用 outputMask 合并本次需要的输出。SDK 按实际调度更新描述符，跳过未用的输出视图。时刻稍后才确定时使用光流复用。批量调用会使已缓存的光流失效，避免逐帧来回切换模式。分步请求可使用同一队列上的不同空闲槽位，按序提交并分别调用 submitted，无需在两次提交之间阻塞等待。回收仍须遵守前述围栏规则。

- 批量使用 api.record。multiplier 为 2～6，outputMask 的第 i 位选择 (i+1)/multiplier。仅选中的输出应非空。掩码为零时只推进历史。
- 指定时刻使用 fxRecordPhasesVulkan。multiplier 与 outputMask 清零。FxRtPhases 填入 1～5 个严格递增的时刻，均在 (0,1) 内，顺序使用输出槽。
- 光流复用使用 fxRecordFlowVulkan 连续送入原帧，multiplier 和 outputMask 为零且不设输出。第二帧产生有效帧对并提交后，调用 fxRecordComposeVulkan 任意多次。沿用当前帧 ID、尺寸和格式，current 为空，时间戳和 flags 为零。可传固定倍率的非空掩码，或传 FxRtPhases。新输入或 reset 会替换或清除缓存。合成调用不会推进历史。

HDR10 PQ 采用 FXRT_HDR10_PQ 和 A2B10G10R10_UNORM_PACK32，scRGB 采用 FXRT_SCRGB 和 RGBA16F，切换编码须重建流。HDR 显示由宿主验证。BGRA8 默认输出 RGBA8，直接输出 BGRA8 要求能力位及显式配置。

## 示例

[sample/main.cpp](sample/main.cpp) 提供完整的离线调用。直接运行 fx_pair 使用合成输入。也可运行下列命令，pair.rgba 按先后拼接两张紧密排列的 RGBA8 原帧。

~~~text
./fx_pair 1280 720 balanced pair.rgba result
~~~

在同一帧对上只计算一次光流，分五次合成 2×～6×，分别输出 result2.rgba 至 result6.rgba。每个文件按时间顺序含 n−1 张生成帧。示例为便于验证每次同步等待和回读，实时宿主应使用 GPU 图像及异步回收，避免照搬这些 CPU 往返操作。

本次为开发和设备验证。MIT 原文见 LICENSE。NDK 静态运行库及第三方通知另见构建产物中的 NOTICE.toolchain，分发前需核对实际依赖和授权范围。
