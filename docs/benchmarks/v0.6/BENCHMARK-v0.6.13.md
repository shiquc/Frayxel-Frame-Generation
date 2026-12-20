# v0.6.13-dev1 · 原生 SDR 接口与三后端实测

2026-12-18，Windows x64，Release。已有 D3D11 应用可继续用原有接口。D3D12 和 Vulkan 应用现在可以直接在自己的设备和命令缓冲上录制插帧，不需要通过 D3D11 或 CPU 传递图像。两种新接口均为开发版，当前只支持固定的纹理绑定和单队列顺序执行。

## 选择接口

|版本|宿主包含的文件|链接的导入库|主要变化|
|---|---|---|---|
|0.6.10|[frayxel.h](../../../native/frayxel.h)|frayxel_gpu.lib|按设备检查 D3D11 视图格式的输入和输出能力|
|0.6.11|[frayxel_d3d12.h](../../../native/frayxel_d3d12.h)|frayxel_d3d12.lib|接收宿主的 D3D12 资源和命令列表|
|0.6.12|[frayxel_vk.h](../../../native/frayxel_vk.h)|frayxel_vk.lib|接收宿主的 Vulkan 设备、图像和命令缓冲|
|0.6.13|同上|按宿主 API 选择一套|3× 和 4× 的对称时间点共用一次合成调度，新增复用计时和自检|

运行时部署所选导入库同名的 DLL。DXIL 和 SPIR-V 已嵌入各自的 DLL。已检查新 DLL 的导入表，均不链接 D3D11 或 frayxel_gpu.dll。开发包中的普通图片 CLI 和 Python 仍走 D3D11 的 8 位内存接口。

### 纹理与精度

|格式|D3D11 / D3D12|Vulkan|输出|
|---|---|---|---|
|RGBA8|R8G8B8A8_UNORM|R8G8B8A8_UNORM|同输入|
|BGRA8|B8G8R8A8_UNORM|B8G8R8A8_UNORM|RGBA8|
|RGB10A2|R10G10B10A2_UNORM|A2B10G10R10_UNORM_PACK32|同输入|
|RGBA16|R16G16B16A16_UNORM|R16G16B16A16_UNORM|同输入|
|RGBA16F|R16G16B16A16_FLOAT|R16G16B16A16_SFLOAT|同输入|

要求两张输入使用相同的 SDR 编码，RGB 在 0 到 1 之间。忽略输入 alpha，输出不透明。RGB10A2 的 R 在最低 10 位。浮点格式也只按 SDR 使用。没有色调映射、色域转换、sRGB 视图、HDR10、scRGB 或 YUV 支持。请在创建纹理前确认格式和用途，不要从 10 位格式推断颜色空间。

D3D11 使用 `fxQueryFormatD3D11(fx, format, &flags)` 查询实际视图格式。返回 0 表示查询成功，flags 为 0 表示不支持。输入检查 FX_SDR_INPUT，输出检查 FX_SDR_OUTPUT。使用 fxCreateD3D11 创建上下文。当前两台适配器上 BGRA8 仅输入，其余四种均可读写。查询结果按设备创建时缓存，录制和查询共用相同的校验。D3D11 保留混合视图格式、按需输出和其他可选模式。

### D3D12 和 Vulkan 宿主接入

两者都支持标准全分辨率、浮点亮度的 2×、3×、4× 纯光流。2× 也可传入 121 个有限浮点权重进行中点融合，创建时复制。暂未移植半分辨率、扩展横移、像素画、性能搜索或按需选择时刻。以下示例展示已准备好资源的宿主如何创建上下文并录制一批命令。

~~~cpp
ID3D12Resource* out12[] = {quarter, middle, threeQuarters};
FxD3D12* fx12 = fxCreateD3D12(device, a, b, 4, out12, 3, nullptr);
if (!fx12) throw std::runtime_error(fxErrorD3D12());
// 每次录制前由宿主准备好纹理状态和同步。
if (fxRecordD3D12(fx12, list)) throw std::runtime_error(fxErrorD3D12());
// 所有使用都已结束且栅栏已完成后调用 fxDestroyD3D12(fx12)。
~~~

~~~cpp
VkImage outVk[] = {quarter, middle, threeQuarters};
FxVulkan* fxVk = fxCreateVulkan(physical, device, width, height,
    VK_FORMAT_A2B10G10R10_UNORM_PACK32, a, b, 4, outVk, 3, nullptr);
if (!fxVk) throw std::runtime_error(fxErrorVulkan());
if (fxRecordVulkan(fxVk, cmd)) throw std::runtime_error(fxErrorVulkan());
// 所有使用都已结束且栅栏已完成后调用 fxDestroyVulkan(fxVk)。
~~~

- 两张输入和倍率减一张独立输出必须在同一设备上，尺寸一致，单 mip、单层、非 MSAA 的二维纹理。输入同格式，输出格式按上表。不要让输出彼此或与输入共享底层存储。输入必须可采样，输出必须可写。
- D3D12 使用打开的 DIRECT 或 COMPUTE 列表，在渲染通道外录制。输入处于 NON_PIXEL_SHADER_RESOURCE，输出处于 UNORDERED_ACCESS。上下文持有资源引用。宿主随后重新绑定自己的描述符堆、计算根签名、参数及管线状态。
- Vulkan 使用 1.1 以上设备，创建逻辑设备时启用 shaderStorageImageWriteWithoutFormat。图像采用 optimal tiling，输入使用 SAMPLED 和 SHADER_READ_ONLY_OPTIMAL，输出使用 STORAGE 和 GENERAL。宿主保证传入的尺寸、格式、用途、设备及图像所有权正确。库创建视图并借用图像，不能从裸 VkImage 反查元数据。录制后按需重新绑定计算管线和描述符集。
- 在一个线程上顺序使用上下文，保持同一计算队列。输入输出状态或布局在录制前后相同。库管理内部临时纹理的依赖，宿主负责外部读写屏障、所有权转移、提交及栅栏。调用成功仅表示完成录制。更新纹理内容可复用上下文，换资源句柄、分辨率、倍率或权重要重建。轮转的多组纹理可分别创建上下文。销毁前先确保录制的命令不会再次提交且 GPU 已完成全部使用。
- 如果源图在宿主中提前被覆盖，或交换链图像不允许直接采样、存储写入，宿主仍可能需要同设备复制或单独的呈现步骤。未验证跨设备共享、多队列并行、游戏注入或实时桌面输出。

## 实测

使用 forest/2 的 00001 与 00009 目录下的 a.png，1920×1080。8 位源图按归一化值写入 RGB10A2。标准全分辨率光流，默认浮点亮度。每个后端预热 8 批，记录 40 批，报告 GPU 时间戳中位数和 P95，单位为毫秒每批。4× 每批生成三张，融合中点每批生成一张。计时不包含上下文创建、文件读写、上传和结果回读。各后端使用各自的队列与时间戳，结果包含命令间隙和屏障开销，不能换算为游戏帧率或显示延迟。

|设备|接口|4× P50|4× P95|融合中点 P50|融合中点 P95|
|---|---|---:|---:|---:|---:|
|T600 Laptop|D3D11|4.560|4.606|3.722|3.756|
|T600 Laptop|D3D12|3.923|5.343|4.233|4.275|
|T600 Laptop|Vulkan|3.977|5.374|3.091|3.304|
|AMD Radeon 核显|D3D11|6.215|6.332|4.731|5.134|
|AMD Radeon 核显|D3D12|6.905|7.425|5.412|5.512|
|AMD Radeon 核显|Vulkan|6.526|6.612|5.289|5.706|

T600 上新接口的 4× 中位数较低，但 D3D11 的 P95 更低。AMD 核显上 D3D11 的两项中位数均最低。建议优先匹配应用已有的图形 API。表中未包含跨 API 搬运成本。

### 合成优化复测

同一镜头另做四轮先后顺序交替的对照，每版本每组 160 个样本。对照组把 1/4 和 3/4 分开计算，合并组由同一着色器写入两张纹理。中点独立计算。下表为毫秒每批。

|设备和接口|分开 P50|合并 P50|降幅|分开 P95|合并 P95|
|---|---:|---:|---:|---:|---:|
|T600 D3D12|4.091|3.926|4.0%|5.699|5.311|
|T600 Vulkan|4.245|4.025|5.2%|4.491|5.301|
|AMD D3D12|7.171|6.927|3.4%|7.593|7.679|
|AMD Vulkan|6.716|6.581|2.0%|7.083|6.770|

保留合并路径。四组中位耗时均下降，T600 Vulkan 和 AMD D3D12 的 P95 有上升。首轮分开与合并的三张输出在 T600 D3D12 有两个像素相差一级，其他三组一致。没有把中位耗时改善视为尾部延迟改善。

### 精度和复用

两块显卡、三种 API 各跑 16 组，共 234 张输出。五种格式的静态渐变均通过字节检查。原生 RGB10A2 渐变的 1,024 级在 4× 和融合中点中完整保留。另有原生 10 位数值构造的 513×259 平移图。林地素材用于对照运动结果，不能代表原生 10 位拍摄素材。

以同设备 D3D11 为参照，林地 4× 的三张输出共 6,220,800 个像素。T600 的 D3D12 和 Vulkan 各有 5 个像素至少一个通道相差超过 8 个 10 位色阶，最大差值 115。AMD 两个后端最大差 1 级。两块显卡的融合中点最大差均不超过 1 级。T600 平移图 3× 的两条路径各有 76 个大偏差像素，最大差 97。偏差原因尚未定位。缺少真实中间帧标签，差值只说明后端一致性。

D3D12 和 Vulkan 在同一上下文先录制 A、A，再把第二张纹理更新为 B，随后连续录制 A、B。D3D11 使用同一对 A、B 重复提交。每组最后一批与独立进程单次调用的原始字节一致。未逐批回读或进行长时间压力测试。

## 构建和复测

普通构建保留 D3D11。用 FRAYXEL_D3D12 或 FRAYXEL_VULKAN 单独启用一个附加后端，或用 FRAYXEL_NATIVE_SDR 启用两者。D3D12 需要可编译 DXIL 的 DXC。Vulkan 还需要 Vulkan SDK 和支持 SPIR-V 的 DXC，必要时用 FX_DXC 指定可执行文件路径。两种单独构建和合并构建均在本机验证。

~~~powershell
cmake -S . -B build-sdr -A x64 -DFRAYXEL_NATIVE_SDR=ON
cmake --build build-sdr --config Release --parallel
ctest --test-dir build-sdr -C Release --output-on-failure
python -m experiments.native_sdr.verify build-sdr 0 quality.csv --game A.png B.png --timings gpu.csv
~~~

如 Vulkan 适配器序号不同，添加 `--vk-adapter` 并核对设备名称。开发包可直接在解压目录自检。每个程序只依赖自己的运行库，测试不需要 Python，数字 0 代表本机第一块适配器。

~~~powershell
.\sdr_d3d11.exe 0 --self-test
.\sdr_d3d12.exe 0 --self-test
.\sdr_vk.exe 0 --self-test
~~~

开发包 results 目录包含两块显卡的误差、计时及交替复测原始数据。设备 0 为 AMD，1 为 T600。ab.csv 的 paired 为 1 时使用合并路径。
