# Frayxel 原生纹理验证

**更新至 v0.6.13-dev3** · 当前程序使用独立的 D3D12 和 Vulkan DLL，着色器已内嵌。参见[动态绑定与稳定性实测](../../docs/benchmarks/v0.6/BENCHMARK-v0.6.13-dev2.md)和[固定绑定及精度实测](../../docs/benchmarks/v0.6/BENCHMARK-v0.6.13.md)。

## 游戏快测

在仓库根目录运行 `python experiments/native_sdr/gameplay.py build/Release/sdr_d3d12.exe 1 data/test quick.csv --quick`。Vulkan 换用 `sdr_vk.exe`。素材目录结构见[连续帧验证](../../docs/benchmarks/v0.6/BENCHMARK-v0.6-validation.md)。快测每个镜头读取前五帧，省略 `--quick` 会逐批启动原生程序处理全片。可选 `--preview 目录` 保存四倍插帧的 PNG。离线进程时间不用于评价帧率。

[临时图像预算](../../docs/benchmarks/v0.6/BENCHMARK-v0.6.13-dev3.md)快测覆盖首次创建超限、拒绝换绑、保留旧槽与释放后用量归零。持续测试 CSV 的 `scratch_bytes` 是采样时各槽临时图像占用之和。

## 复测动态纹理

在开发包或 Release 目录中运行下列命令。首个数字为适配器索引，两个 API 的编号可能不同，请核对控制台打印的显卡名。

~~~powershell
.\sdr_d3d12.exe 0 --stress 0
.\sdr_vk.exe 0 --stress 0
.\sdr_d3d12.exe 0 --stress 600 > dx12.csv
.\sdr_vk.exe 0 --stress 600 > vk.csv
.\sdr_d3d12.exe 0 --stress profile > bind12.csv
.\sdr_vk.exe 0 --stress profile > bindvk.csv
.\sdr_d3d12.exe 0 --stress pinned > pin12.csv
.\sdr_vk.exe 0 --stress pinned > pinvk.csv
~~~

- 快测运行 64 轮，交替合并和分开提交三个槽，中途释放后重新绑定。正整数为持续测试秒数，每轮合并提交三个槽，至少 64 轮。两种模式均回读每张输出中央的 8×8 像素，检测出错立即以非零状态退出。完成后检查退出码，不能仅凭 CSV 行数判断通过。
- `profile` 预热 64 轮后记录 1,024 轮，每行是一槽的 CPU 绑定耗时，单位微秒。每 16 轮同时改变尺寸和格式。`pinned` 保持每个槽的尺寸和格式固定，在 360p、720p 和 1080p 之间轮转。
- `verify.py` 增加 `--rebind`，逐字节比较同一后端固定绑定和换绑后的整帧输出。原有的跨后端误差列保持原定义。
- [公共循环](stress.h)、[D3D12 宿主](stress_d3d12.h)、[Vulkan 宿主](stress_vk.h)展示栅栏检查、纹理轮换和释放。上传、等待与回读属于测试程序，DLL 只录制命令。

## v0.6.9 原型记录

2026-12-18，Windows x64，基于 v0.6.9-dev1。D3D11 的公共纹理接口已放宽格式限制。D3D12 和 Vulkan 目前是两个独立的单批验证程序，暂未导出给宿主使用的 DLL 接口。普通构建保留原来的依赖。

## 数据路径

三条路径共用 [midpoint.hlsl](../../frayxel/midpoint.hlsl)。[plan.h](plan.h) 描述标准全分辨率、浮点亮度的计算顺序。每一批先建亮度金字塔，再从粗到细估计双向位移，最后读取原图合成。纯光流支持 2×、3×、4×，对称时刻分开调度。另测 2× 的 [motion.json](../../frayxel/motion.json) 融合模型，沿用原有 121 个权重，无需重新训练。实验不含半分辨率、像素画、扩展横移或按需输出。

- [D3D12](d3d12.cpp) 将 DXIL 计算管线录入原生计算命令列表。输入为可供非像素着色器读取的资源，输出为 UAV。每个步骤有独立的常量和描述符，写完的中间纹理切换到读取状态。
- [Vulkan](vk.cpp) 使用 SPIR-V、VkImageView、描述符集和计算队列。输入布局为 SHADER_READ_ONLY_OPTIMAL，核函数写入 GENERAL。要求设备启用 shaderStorageImageWriteWithoutFormat，具体格式需要支持过滤采样或存储写入。实验使用同一队列族。
- 两个程序均直接使用各自的纹理。通过导入表确认二者均不依赖 D3D11 或 frayxel_gpu.dll。输入上传和结果读回只在测试程序的 record 调用外，用于喂入文件和比对。插帧计算内部没有跨 API 共享、整图格式转换或 CPU 中转。测试程序每次创建资源并等待完成，不能用进程耗时评估实时性能。

宿主接入时需要在同一设备保留可采样的两张原帧，并准备独立可写输出。游戏若立即覆盖前一帧、交换链图像不可采样或目标不允许存储写入，仍可能需要同设备复制或单独的呈现步骤。不能保证任意游戏从渲染到显示全程零拷贝。

## 测试格式

|输入|D3D 视图|Vulkan 视图|输出|
|---|---|---|---|
|RGBA8|R8G8B8A8_UNORM|R8G8B8A8_UNORM|同输入|
|BGRA8|B8G8R8A8_UNORM|B8G8R8A8_UNORM|RGBA8|
|RGB10A2|R10G10B10A2_UNORM|A2B10G10R10_UNORM_PACK32|同输入|
|RGBA16|R16G16B16A16_UNORM|R16G16B16A16_UNORM|同输入|
|RGBA16F|R16G16B16A16_FLOAT|R16G16B16A16_SFLOAT|同输入|

默认模式下，两张图必须使用同一 SDR 编码、全范围 0 到 1。输入 alpha 忽略，输出不透明。10 位打包时 R 占最低 10 位。不根据纹理格式猜测颜色空间。CPU 图像接口和 PNG 命令行保持 8 位。验证 10 位时建议保留默认浮点亮度。

## HDR 验证

v0.7.4 新增 `scrgb`、`hdr10` 参数，对应线性 RGBA16F 和全范围 PQ RGB10A2。`half` 与 `rgb10` 仍按 SDR 处理。见 [HDR 接入](../../docs/integration.md#hdr-接入)和[测试报告](../../docs/benchmarks/hdr/README.md)。

在仓库根目录执行 `python -m experiments.native_sdr.hdr BUILD SCRATCH --adapters 0`，传入三后端 Release 构建目录和已有的外部临时目录。可加 `--baseline OLD_BUILD` 逐字节比较旧版高精度 SDR 输出，或加 `--bench FILE.csv` 记录 GPU 时间。

## SDR 实测

AMD Radeon 核显和 NVIDIA T600 Laptop，三个 API，每个设备和 API 运行 16 组、生成 39 张，共 234 张。静态渐变按预期原始字节核对，RGB10A2 的 1,024 个等级在三条路径均完整保留。其余格式静态结果同样通过。运动测试以同设备 D3D11 输出为参照，统计各通道误差，单位为满量程的 1/1023。没有真实中间帧标签，不能据此判定画质优劣。

下表为 forest/2 的 00001 和 00009 目录中 a.png 的 1080p 结果。源图只有 8 位，按归一化值打包进 10 位纹理。4× 累计三张输出共 6,220,800 个像素。大偏差指某个 RGB 通道的绝对差值超过 8 个 10 位色阶。

|设备|原生路径|4× 平均绝对差|4× 最大差|4× 大偏差像素|融合中点最大差|
|---|---|---:|---:|---:|---:|
|T600|D3D12|0.00002904|115|5|1|
|T600|Vulkan|0.00002535|115|5|1|
|AMD 核显|D3D12|0.00000038|1|0|1|
|AMD 核显|Vulkan|0.00000075|1|0|0|

在原生 10 位数值构造的 513×259 平移图中，T600 上 3× 的两条新路径各有 76 个大偏差像素，最大差 97。跨编译器和不同调度方式的输出尚未逐位一致，具体原因待定位。建议先保存中间运动场定位偏差，接着实现可复用的宿主命令录制接口，再测连续多批、队列同步、资源重建与 GPU 时间。

## 复现

使用支持 SPIR-V 和 DXIL 的 DXC、Vulkan 开发头文件和导入库。部分 Windows SDK 内置 DXC 缺少 SPIR-V 生成器。可通过 CMake 的 FX_DXC 指定编译器，Vulkan_INCLUDE_DIR 与 Vulkan_LIBRARY 指定本地依赖。运行验证脚本使用项目的 Python 依赖。

~~~powershell
cmake -S . -B build-sdr -A x64 -DFRAYXEL_NATIVE_SDR=ON
cmake --build build-sdr --config Release --parallel
ctest --test-dir build-sdr -C Release --output-on-failure
python -m experiments.native_sdr.verify build-sdr 0 result.csv --game A.png B.png
~~~

省略 --game 时只跑渐变和人工平移。若适配器顺序不同，用 --vk-adapter 指定对应的 Vulkan 序号，并核对日志里的设备名。

单独使用验证包时，在解压根目录运行下列命令。末尾输出文件为连续三张无头 RGB10A2 图像。输入文件包含两张紧密排列的 1024×64 静态渐变。把 4 改为 model 可测试融合中点。根据本机适配器顺序修改序号。

~~~powershell
.\sdr_d3d11.exe 0 1024 64 rgb10 4 ramp.bin out11.bin
.\sdr_d3d12.exe 0 1024 64 rgb10 4 ramp.bin out12.bin
.\sdr_vk.exe 0 1024 64 rgb10 4 ramp.bin outvk.bin
Get-FileHash out11.bin,out12.bin,outvk.bin
~~~
