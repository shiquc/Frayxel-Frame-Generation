# Frayxel Frame Generation

![FXFG 标准版 4× 帧生成：山路过弯合成场景中，路标在两张输入帧和三张中间帧中的变化](docs/images/fxfg-4x-mountain-road.webp)

![FXFG 标准版 4× 帧生成：山寺突进合成场景中，人物发髻在两张输入帧和三张中间帧中的变化](docs/images/fxfg-4x-temple.webp)

**v0.7.0-dev5 · D3D11 / D3D12 / Vulkan 实时 SDK 和双帧接口 · Windows x64**

Frayxel Frame Generation（FXFG，帧跃）的 [Windows x64 开发包](packages/Frayxel-SDK-0.7.0-dev5-win64.zip) 包含三个后端的 DLL、头文件、导入库、CMake 配置、独立示例和 SHA-256 清单。解压后按[接入指南](docs/integration.md)验证。可按游戏图形 API 单独分发对应后端。

给定两张等大的 SDR 画面，估计一次双向光流，依次生成 1、2 或 3 张中间帧。沿用 v0.5 第 42 轮的纯光流和中点合成。原有 2× 模型、CPU 参考实现和训练接口保留。限帧和呈现仍由宿主负责。

## 三后端实时 SDK

宿主界面只提供两个[合成档位](docs/integration.md#合成档位)。**标准版**默认使用全分辨率光流，优先保证画面质量。**性能版**减少搜索候选并启用半分辨率光流，降低 GPU 开销。两个档位均支持 2× 至 4× 和自适应生成，无需模型文件。

[D3D11](native/frayxel_rt_d3d11.h) 沿用逐帧提交接口。[D3D12](native/frayxel_rt_d3d12.h) 和 [Vulkan](native/frayxel_rt_vk.h) 在宿主原生命令中录制，宿主确认提交或取消，并按完成栅栏回收资源。三者共用 [V1 数据结构](native/frayxel_rt.h)，支持历史快照、按需选槽和异步 GPU 分段计时。详见[接入指南](docs/integration.md)、[本版验证记录](docs/benchmarks/BENCHMARK-v0.7.0-dev5.md)及[全部评测报告](docs/benchmarks/)。

默认只构建 D3D11。完整 SDK 需支持 SPIR-V 的 DXC 及 Vulkan SDK。安装单个组件时在最后一条命令追加 `--component D3D11`、`--component D3D12` 或 `--component Vulkan`。

~~~powershell
cmake -S . -B build -A x64 -DFRAYXEL_NATIVE_SDR=ON
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
cmake --install build --config Release --prefix "$PWD/build/Frayxel-SDK"
~~~

## 双帧命令行快速开始

命令行程序由源码构建，位于构建目录的 Release 子目录。实时 SDK 分发包只包含库和接入示例。

~~~powershell
.\frayxel.exe A.png B.png outputs\mid.png --multiplier 2 --luma8
.\frayxel.exe A.png B.png outputs\triple.png --multiplier 3 --luma8
.\frayxel.exe A.png B.png outputs\quad.png --multiplier 4 --luma8
~~~

|倍率|插值时刻|以上命令的输出|
|---|---|---|
|2×|1/2|`mid.png`|
|3×|1/3、2/3|`triple-1.png`、`triple-2.png`|
|4×|1/4、1/2、3/4|`quad-1.png`、`quad-2.png`、`quad-3.png`|

显式指定 `--multiplier` 使用纯光流，可与 `--performance`、`--luma8` 或 `--luma-mixed` 搭配，不能传模型文件。省略倍率时默认使用 2× 融合模型，`--flow-only`、`--half-flow`、`--pixel-art` 或 `--wide-motion` 会改用纯光流。升级时请同步替换 EXE 和 DLL。标准及性能模式的全部倍率都已预编译，开发包无需外置 HLSL。建议解压到新目录，避免旧版同名 HLSL 覆盖内置版本。

~~~python
from frayxel.gpu import D3D11

with D3D11(luma8=True) as gpu:
    frames = gpu.interpolate_batch(a, b, 4)  # uint8 RGB, (3, H, W, 3)
    print(gpu.embedded_shaders, gpu.timing.flow_ms, gpu.timing.fusion_ms)
~~~

在 D3D11 宿主中，为每个中间帧准备一张独立的输出纹理。使用下方的 `fxCreateD3D11` 建立上下文后，可按以下方式提交整批。返回成功表示已提交命令，按 A、三个输出、B 的顺序使用画面。

[v0.6.13-dev3 游戏快测与显存预算](docs/benchmarks/BENCHMARK-v0.6.13-dev3.md)在 D3D12 和 Vulkan 中集中分配每个槽的临时图像显存。旧入口继续可用。需要限制临时图像用量时可改用 `fxCreateBudgetedD3D12` 或 `fxCreateBudgetedVulkan`，最后一个参数为字节数，0 表示不限额。

[v0.6.13-dev2 动态纹理与稳定性实测](docs/benchmarks/BENCHMARK-v0.6.13-dev2.md)增加 D3D12 和 Vulkan 的三槽绑定。宿主可以逐批更换输入、输出及 SDR 分辨率，原有录制函数继续使用槽 0。换绑前传入该槽上次提交的完成栅栏，返回 1 表示仍在忙，可改用其他空闲槽。更换交换链前先释放所有引用旧图的槽。开发包内运行 `sdr_d3d12.exe 0 --stress 0` 或 `sdr_vk.exe 0 --stress 0` 可快速自检，最后的 0 改为 600 可运行十分钟。

[v0.6.10 至 v0.6.13 接口与实测](docs/benchmarks/BENCHMARK-v0.6.13.md)覆盖 10 位 SDR 和三个原生后端。图片命令行和 Python 继续使用 D3D11。宿主可按需链接独立的 [D3D12](native/frayxel_d3d12.h) 或 [Vulkan](native/frayxel_vk.h) 开发库。默认构建只启用 D3D11。源码构建可用 `-DFRAYXEL_D3D12=ON` 或 `-DFRAYXEL_VULKAN=ON` 单独启用附加后端，或用 `-DFRAYXEL_NATIVE_SDR=ON` 同时启用。D3D12 需要 DXC，Vulkan 需要支持 SPIR-V 的 DXC 和 Vulkan SDK。

D3D11 宿主可在分配纹理前调用 `fxQueryFormatD3D11`。例如，RGB10A2 输入输出均需要时，检查 `DXGI_FORMAT_R10G10B10A2_UNORM` 返回的标志是否同时包含 `FX_SDR_INPUT` 和 `FX_SDR_OUTPUT`。库不会自动降到 8 位。

~~~cpp
ID3D11UnorderedAccessView* outputs[] = {quarter, middle, threeQuarters};
if (fxInterpolateD3D11(fx, a, b, 4, outputs, 3))
    throw std::runtime_error(fxLastError());
~~~

内存接口 `fxInterpolate` 需要连续的 `(倍率 - 1) × 宽 × 高 × 4` 字节输出缓冲。所有接口见 [frayxel.h](native/frayxel.h)。[首轮测试](docs/benchmarks/BENCHMARK-v0.6-dev1.md)记录分时刻画质、时间反转、2× 回归和整批 GPU 耗时。

[v0.6.9 纹理按需生成](docs/benchmarks/BENCHMARK-v0.6.9.md)允许宿主在提交前跳过赶不上显示的时刻。比如 4× 只需要 3/4 帧时，仅需为该时刻提供一张输出纹理。

~~~cpp
ID3D11UnorderedAccessView* selected[] = {nullptr, nullptr, threeQuarters};
if (fxInterpolateSelectedD3D11(fx, a, b, 4, selected, 3))
    throw std::runtime_error(fxLastError());
~~~

始终传入倍率减一项，保留原来的时间顺序。至少一项非空。所有时刻都来不及时，宿主直接跳过调用。原有 `fxInterpolateD3D11` 仍要求传齐输出。库不判断显示期限，也不会取消已提交的工作。

[v0.6.8 内存传输实测](docs/benchmarks/BENCHMARK-v0.6.8.md)覆盖连续插帧、CPU 回读和显存占用。若输入依次为 A、B、C、D，首批传 A 和 B，后续只上传新到的一张。每批仍独立估计两帧之间的运动。

~~~python
with D3D11(luma8=True, half_flow=True) as gpu:
    ab = gpu.interpolate_batch(a, b, 4)
    bc = gpu.interpolate_next(c, 4)
    cd = gpu.interpolate_next(d, 4)
~~~

C 接口先用 `fxInterpolate` 或 `fxInterpolateRGB`，再调用 `fxInterpolateNext` 或 `fxInterpolateNextRGB`。输入始终是 RGBA8，新接口只需传入新帧。输出格式由本次调用决定。一个上下文只保留最近一张末帧，允许更改倍率。跳转、换源、尺寸变化、模型调用、特征采样或传输失败后，请重新提交一对原帧。纹理直连仍由宿主管理两张输入。

[v0.6.7 高分辨率实测](docs/benchmarks/BENCHMARK-v0.6.7.md)提供可选的半分辨率光流。1440p 或 4K 下需要降低 GPU 耗时时，可用 `--multiplier 4 --luma8 --half-flow`。运动估计的宽高各减半，合成仍直接读取全分辨率输入。再加 `--performance` 可省去半像素校正。细线、小物体和运动边缘可能出现更多误差，默认关闭。

Python 使用 `D3D11(luma8=True, half_flow=True)` 配合 `interpolate_batch` 或 `interpolate(..., flow_only=True)`。C 接口用 `fxSetHalfFlow(fx, 1)` 开启，传 `0` 关闭。支持两种内置着色器的 2×、3×、4× 纯光流，模型路径不受影响。短边不足 40 像素时自动使用原光流。

[v0.6.6 快速横移实测](docs/benchmarks/BENCHMARK-v0.6.6.md)针对两个输入帧之间存在大幅水平位移的场景。用 `--multiplier 4 --luma8 --wide-motion` 试用。Python 用 `D3D11(luma8=True, wide_motion=True)` 配合 `interpolate_batch` 或 `interpolate(..., flow_only=True)`。C 接口用 `fxSetWideMotion(fx, 1)` 开启，传 `0` 关闭。支持内置标准和性能着色器的 2×、3× 和 4× 纯光流。重复纹理、透视变化可能造成误匹配，普通游戏建议保持默认关闭。

[v0.6.5 像素画实测](docs/benchmarks/BENCHMARK-v0.6.5.md)针对纯色背景上独立移动的小图案。用 `--multiplier 4 --luma8 --pixel-art` 试用，支持 2×、3× 和 4×。Python 用 `D3D11(luma8=True, pixel_art=True)` 配合 `interpolate_batch` 或 `interpolate(..., flow_only=True)`。C 接口用 `fxSetPixelArt(fx, 1)` 开启，传 `0` 关闭。仅支持内置着色器的纯光流路径。默认关闭，3D 游戏建议保持关闭。角色落地、突然转向或中途被遮挡时仍可能错位。

[v0.6.4 RGB 回读实测](docs/benchmarks/BENCHMARK-v0.6.4.md)覆盖内存接口和精度切换。只需要 RGB 时可调用 `fxInterpolateRGB`，输入仍为两张 RGBA8，输出缓冲区为连续的 `(倍率 - 1) × 宽 × 高 × 3` 字节。内置着色器在 GPU 上打包，自定义 HLSL 由 CPU 去掉透明通道。Python 纯光流单帧和批量接口使用内置着色器时自动选择新路径。原有 RGBA 与纹理接口保持兼容。

[v0.6.3 GPU 实测](docs/benchmarks/BENCHMARK-v0.6.3.md)覆盖双向搜索和对称时刻合成。内置 3× 在一次合成调度中输出两帧，4× 另用原有中点路径。T600 上 1080p 整批 GPU 中位耗时分别降低 9.38% 和 7.49%。自定义 HLSL 沿用原有调度方式。

[v0.6.2 实测](docs/benchmarks/BENCHMARK-v0.6.2.md)记录启动耗时、批量回读和 Python 转换开销。C/C++ 可向两个创建函数传入 `FX_SHADER_STANDARD` 或 `FX_SHADER_PERFORMANCE`，通过 `fxUsesEmbeddedShaders(fx)` 检查是否使用内置着色器。

CLI 优先读取 EXE 旁的同名 HLSL。Python 标准模式优先读取包内的 `midpoint.hlsl`，性能模式优先读取 DLL 旁的 `midpoint-performance.hlsl`。文件与内置源码逐字节一致时复用预编译结果，有差异时动态编译。显式指定的路径必须存在。自定义着色器在创建时读取一次，首次 3× / 4× 按需从同一份源码编译额外入口。修改源码后请重建上下文。

[连续帧验证](docs/benchmarks/BENCHMARK-v0.6-validation.md)覆盖 15 个镜头、3,454 次过渡。3× 和 4× 在两张插帧之间的运动边缘误差较高，尤其要留意 2D 小物体。使用 `python -m frayxel.batch_sequence data/test runs/temporal.csv` 复测。

<details>
<summary>v0.5 研究记录与历史版本</summary>

[第 49 轮预训练教师和蒸馏](docs/benchmarks/BENCHMARK-v0.5-dev49.md)比较 RIFE 4.25 Lite、三个 4,200 参数学生及双路混合。96 组录像中，光流与 RIFE 学习混合提高 0.343 dB，等权混合提高 0.352 dB。纯蒸馏只提高 0.012 dB，遗漏边缘增加。两种混合都需要完整教师输出，保留[离线实验](experiments/teacher49/README.md)，运行版继续推荐第 42 轮 `--flow-only --luma8`。

[第 48 轮稀疏全局匹配](docs/benchmarks/BENCHMARK-v0.5-dev48.md)在 10% 区块内尝试两种运动。96 组录像汇总比第 42 轮提高 0.051 dB，2D 连续画面提高 0.216 dB，林地下降 0.717 dB。保留[离线实验](experiments/sparse48/README.md)，建议继续使用第 42 轮 `--flow-only --luma8`。

[第 47 轮双向运动网络](docs/benchmarks/BENCHMARK-v0.5-dev47.md)用两帧直接预测中点采样位置和可见性。96 组录像汇总为 28.05 dB，低于第 42 轮的 29.26 dB，五类连续镜头的运动边缘时序误差都增加。保留[独立 CPU 实验](experiments/midpoint47/README.md)，暂停这版网络的 GPU 移植。推荐继续用第 42 轮 `--flow-only --luma8`。

[第 46 轮低分辨率运动传播](docs/benchmarks/BENCHMARK-v0.5-dev46.md)让每个 4×4 区块从邻近位置借用运动。T600 上 1080p 总 P95 为 2.131 ms，仅用中心位移的对照版为 1.708 ms。邻域版相对第 42 轮的 96 组录像汇总 PSNR 增加 0.056 dB，净多遗漏 34,485 个参考边缘像素。两版都留作独立实验，继续推荐第 42 轮 `--flow-only --luma8`。

[第 45 轮局部运动修正](docs/benchmarks/BENCHMARK-v0.5-dev45.md)在两路光流附近重新采样，由 145 参数模型判断是否采用新颜色。96 组录像中 89 组 PSNR 提高，汇总只增加 0.019 dB，净多遗漏 50,068 个真实边缘像素。T600 上 1080p GPU 总 P95 从 1.470 增至 2.074 ms。推荐继续使用第 42 轮 `--flow-only --luma8`，常规运行版未改动。

[第 44 轮轻量 AI 实测](docs/benchmarks/BENCHMARK-v0.5-dev44.md)保留第 42 轮的 `--flow-only --luma8` 作为推荐配置。57 参数模型调节原图均值占比，96 组录像汇总 PSNR 提高 0.030 dB，遗漏边缘从 9.53% 增至 10.04%，T600 上 1080p 总 P95 从 1.469 增至 1.651 ms。实验着色器单独导出，常规构建和默认权重不变。

[第 43 轮路线评估](docs/benchmarks/BENCHMARK-v0.5-dev43.md)保留第 42 轮运行版。额外复核运动轨迹让 96 组录像汇总提高 0.020 dB，1080p GPU 总 P95 增加 12.7%。现有 AI 在同一批录像上也未超过纯光流。

[第 42 轮重复纹理实测](docs/benchmarks/BENCHMARK-v0.5-dev42.md)在 D3D11 纯光流最粗层复核另一种位移。推荐先试 `--flow-only --luma8`，T600 Laptop GPU 上 1080p 总 P95 为 1.465 ms。60 组新增条纹的旧位置平均误差下降 22%，其中 12 组变差。96 组游戏录像的逐帧 MSE 不变，林地列车有局部回退。请同时更新 DLL 和着色器。

[第 41 轮运动细线实测](docs/benchmarks/BENCHMARK-v0.5-dev41.md)改进 D3D11 纯光流对移动边缘的采样与合成。推荐先试 `--flow-only --luma8`。T600 Laptop GPU 上 1080p 总 P95 为 1.442 ms，96 组录像中 82 组优于第 40 轮同档。体素和赛车遗漏边缘减少，重复细线的旧位置仍可能留下残影。模型融合、训练和 CPU 参考版保持原样。

[第 40 轮纯光流实测](docs/benchmarks/BENCHMARK-v0.5-dev40.md)在合成时检查两条轨迹的端点是否一致，并结合绝对和相对色差分配权重。1080p 八候选全 8 位总 P95 为 1.436 ms，96 组录像中 82 组比上轮同档提高。新增混合精度档，P95 为 1.483 ms，合成暗场和体素地形误差更低。两档均有部分细边缘损失。需同步更新 EXE、DLL 和着色器。

[第 39 轮亮度精度实测](docs/benchmarks/BENCHMARK-v0.5-dev39.md)新增 D3D11 推理选项 `--luma8`。在 T600 Laptop GPU 上，1080p 八候选纯光流总 P95 从 2.010 降到 1.422 ms，四候选从 1.780 降到 1.292 ms。96 组游戏录像的汇总 PSNR 基本持平，暗场和部分运动边缘会退化。默认保留原精度。

[第 38 轮纯光流实测](docs/benchmarks/BENCHMARK-v0.5-dev38.md)改进 D3D11 的 `--flow-only`。它按修正后的双向颜色误差分配权重，在两条轨迹都不可靠时有限度地混入原图均值。可以配合 `--performance`。需要同步更新 DLL 和着色器。默认 AI、训练采样和 CPU 参考版不变。

[第 37 轮 CUDA 实验与复测方法](docs/benchmarks/BENCHMARK-v0.5-dev37.md) · [第 36 轮局部细化](docs/benchmarks/BENCHMARK-v0.5-dev36.md)。CUDA 原型仅供离线对照，常规构建和运行无需 CUDA。T600 上 CUDA 融合更快，含纹理交接的总耗时仍高于 D3D11 性能模式。

[v0.5 第三十五轮实测](docs/benchmarks/BENCHMARK-v0.5-dev35.md) · [第三十四轮实测](docs/benchmarks/BENCHMARK-v0.5-dev34.md) · [第三十三轮实测](docs/benchmarks/BENCHMARK-v0.5-dev33.md) · [第三十二轮实测](docs/benchmarks/BENCHMARK-v0.5-dev32.md) · [第三十一轮实测](docs/benchmarks/BENCHMARK-v0.5-dev31.md) · [第三十轮实测](docs/benchmarks/BENCHMARK-v0.5-dev30.md) · [第二十九轮实测](docs/benchmarks/BENCHMARK-v0.5-dev29.md) · [第二十八轮实测](docs/benchmarks/BENCHMARK-v0.5-dev28.md) · [第二十七轮实测](docs/benchmarks/BENCHMARK-v0.5-dev27.md) · [v0.5 第三轮实测](docs/benchmarks/BENCHMARK-v0.5-dev3.md) · [第二轮与测速方法](docs/benchmarks/BENCHMARK-v0.5-dev2.md) · [首轮与连续帧导入](docs/benchmarks/BENCHMARK-v0.5-dev.md) · [开发路线](ROADMAP.md) · [实现、依赖与权重来源](PROVENANCE.md) · [v0.4.0 实机录像评测](docs/benchmarks/BENCHMARK-v0.4.md) · [上一版 v0.3.0](https://github.com/shiquc/Frayxel-Frame-Generation/tree/821213402e63fbe5183dff10747c75ff8e0420e7)

当前 main 的 GPU 版沿用[第五轮](docs/benchmarks/BENCHMARK-v0.5-dev5.md)的中点轨迹选择、[第六轮](docs/benchmarks/BENCHMARK-v0.5-dev6.md)的零误差提前退出和精细层双运动候选。[第七轮](docs/benchmarks/BENCHMARK-v0.5-dev7.md)根据局部匹配代价调整中间层的采样范围。[第八轮](docs/benchmarks/BENCHMARK-v0.5-dev8.md)合并两个方向的部分融合计算，保留第七轮光流和默认权重。[第九轮](docs/benchmarks/BENCHMARK-v0.5-dev9.md)在大位移区域扩大亮度采样范围。[第十轮](docs/benchmarks/BENCHMARK-v0.5-dev10.md)在粗层对较差的局部匹配增加半像素细化与远距离搜索。[第十一轮](docs/benchmarks/BENCHMARK-v0.5-dev11.md)在中间层沿水平和垂直方向寻找更快的前景运动。[第十二轮](docs/benchmarks/BENCHMARK-v0.5-dev12.md)将这组额外候选限制在位移超过一个网格间距的区域。[第十三轮](docs/benchmarks/BENCHMARK-v0.5-dev13.md)增加相对纯光流的融合损失和评测指标，保持默认权重不变。[第十四轮](docs/benchmarks/BENCHMARK-v0.5-dev14.md)支持用连续镜头训练融合网络的时序一致性。[第十五轮](docs/benchmarks/BENCHMARK-v0.5-dev15.md)增加双路失配诊断，遮挡颜色修正实验因时序回退未启用。[第十六轮](docs/benchmarks/BENCHMARK-v0.5-dev16.md)扩大快速运动区域的精细层采样范围。[第十七轮](docs/benchmarks/BENCHMARK-v0.5-dev17.md)调整快速运动的横纵采样位置并评测运动边缘。[第十八轮](docs/benchmarks/BENCHMARK-v0.5-dev18.md)按位移区间诊断融合收益并测试评分校准。[第十九轮](docs/benchmarks/BENCHMARK-v0.5-dev19.md)支持加载推理模型开始微调，保留原默认权重。[第二十轮](docs/benchmarks/BENCHMARK-v0.5-dev20.md)降低精细层扩大采样范围的位移门槛，并固定基准失配位置做对照。[第二十一轮](docs/benchmarks/BENCHMARK-v0.5-dev21.md)跟踪新增与消除的双路失配。[第二十二轮](docs/benchmarks/BENCHMARK-v0.5-dev22.md)按基准运动轨迹偏差统计误差变化。[第二十三轮](docs/benchmarks/BENCHMARK-v0.5-dev23.md)增加运动边缘时序误差统计。[第二十四轮](docs/benchmarks/BENCHMARK-v0.5-dev24.md)增加固定原图均值权重下的双向融合诊断。[第二十五轮](docs/benchmarks/BENCHMARK-v0.5-dev25.md)增加双向融合监督，使用新赛车镜头独立复核游戏微调权重。稳定版本见 [v0.4.0](https://github.com/shiquc/Frayxel-Frame-Generation/tree/d0aa6f8497735b512ee6008eec52abcaadb21260)。

</details>

独立 EXE、Python 和 DLL 的内存接口适合离线验证。D3D11 程序还可以直接把两张显存纹理传给 DLL，将结果写入输出纹理，无需把画面传回 CPU。

## Windows 原生运行

在仓库根目录操作。需要 64 位 Windows、D3D11 功能级别 11.0 的显卡、CMake 3.20+、Visual Studio C++ 桌面开发工具及含 C++/WinRT 的 Windows SDK。

~~~powershell
cmake -S . -B build -A x64
cmake --build build --config Release
.\build\Release\frayxel.exe A.png B.png outputs\mid.png
.\build\Release\frayxel.exe A.png B.png outputs\flow.png --flow-only
.\build\Release\frayxel.exe A.png B.png outputs\custom.png runs\gpu\model.json
~~~

前三条命令可直接使用已有的 8 位 SDR 图片。第四条使用纯光流，跳过融合网络并保留固定白色笔画保护。最后一条使用自训模型。独立运行时将 `frayxel.exe`、`frayxel_gpu.dll` 和 `motion.json` 放在同一目录，目标电脑需要 x64 Visual C++ 运行库。程序默认选择独立显存最多的硬件适配器。

可选的 `--performance` 将精细层每方向的候选从 8 个减至 4 个，保留全分辨率融合。T600 上 1080p AI 总 P95 降低约 9%，赛车回归集 PSNR 下降约 0.052 dB，详见[性能与画质对照](docs/benchmarks/BENCHMARK-v0.5-dev35.md)。默认仍使用完整搜索。该选项可与纯光流或指定模型搭配。

~~~powershell
.\build\Release\frayxel.exe A.png B.png outputs\fast.png --performance
.\build\Release\frayxel.exe A.png B.png outputs\fast-flow.png --flow-only --performance
python -m frayxel interpolate A.png B.png outputs/fast.png --backend d3d11 --performance
~~~

Python 的 `evaluate` 同样支持该开关。直接调用时用 `D3D11(performance=True)`。C++ 的 `fxCreate` 和 `fxCreateD3D11` 可直接传入 `FX_SHADER_PERFORMANCE`。训练仍使用默认着色器。

默认亮度金字塔使用双通道半精度浮点。`--luma8` 将所有层改为双通道 8 位归一化值，`--luma-mixed` 只改最细四层，更粗的层仍存为半精度浮点。两者互斥，均保留原图、运动矢量和最终合成精度。先试八候选全 8 位，遇到暗场和重复纹理可切换到混合精度，耗时优先时再加 `--performance`。

~~~powershell
.\build\Release\frayxel.exe A.png B.png outputs\flow8.png --flow-only --luma8
.\build\Release\frayxel.exe A.png B.png outputs\mixed.png --flow-only --luma-mixed
.\build\Release\frayxel.exe A.png B.png outputs\fast8.png --flow-only --performance --luma8
python -m frayxel interpolate A.png B.png outputs/flow8.png --backend d3d11 --flow-only --luma8
~~~

两种选项支持纯光流和模型融合，Python 的 `evaluate` 也可使用。Python 接口为 `D3D11(luma8=True)` 或 `D3D11(luma_mixed=True)`。更新 DLL 后，内存和纹理上下文均可调用 `fxSetLumaMode(context, FX_LUMA_MIXED)`，另外两档为 `FX_LUMA_FLOAT16` 和 `FX_LUMA_UNORM8`。原 `fxSetLuma8` 接口仍可用。切换精度后，同尺寸下次调用只替换格式有变化的亮度层，保留运动纹理和输入输出缓存。设备需支持 `R8G8_UNORM` 采样与 UAV 写入。设置失败时返回非零值并保留原配置。训练沿用原精度。

C++ 调用接口见 [native/frayxel.h](native/frayxel.h)。每个工作线程创建一个上下文，顺序复用，结束时调用 `fxDestroy`。传入紧密排列的 RGBA8 内存和 121 个 float 权重，按 `w[8][12]`、`b[12]`、`out[12]`、`bias[1]` 排列。权重指针为空时使用纯光流合成着色器。使用返回码检查失败，并在同一线程读取 `fxLastError()`。

## 接入 D3D11 纹理

链接 `frayxel_gpu.lib`，包含 `frayxel.h`，运行时提供 DLL、着色器和权重。下面的 `device` 来自宿主，`weights` 指向按上文顺序展开的 121 个 float。JSON 读取示例见 [native/main.cpp](native/main.cpp) 中的 `readModel`。

~~~cpp
// 初始化时创建一次，使用内置标准模式
FxContext* fx = fxCreateD3D11(FX_SHADER_STANDARD, device);
if (!fx) throw std::runtime_error(fxLastError());

// A 和 B 就绪后，在宿主的即时上下文线程上调用
if (fxMidpointD3D11(fx, frameA_SRV, frameB_SRV, weights, midpoint_UAV)) {
    // 宿主可记录 fxLastError() 并跳过此帧
}

// 退出或更换设备时释放
fxDestroy(fx);
~~~

- 三个视图属于同一设备，均为同尺寸、非 MSAA、非数组的 Texture2D，起始 mip 为 0。输入 SRV 和独立输出 UAV 支持 RGBA8、RGB10A2、RGBA16 UNORM 及 RGBA16_FLOAT。输入还可用 BGRA8 UNORM。需要设备支持相应的过滤采样或 UAV 写入。后续采样时，创建输出纹理需同时指定 `D3D11_BIND_SHADER_RESOURCE`。
- 两张输入应使用相同的 SDR 编码，颜色值在 0 到 1 之间。10 位输出建议使用 RGB10A2 和默认浮点亮度。接口不转换色域、传递函数或范围，不接受 sRGB 视图。HDR10 和扩展范围 scRGB 暂未支持。
- 设备需能创建延迟上下文。DLL 在延迟上下文记录命令，再由即时上下文执行并恢复管线状态。调用返回 0 代表已提交。可在同一即时上下文继续排队读取结果。跨设备、CPU 读取或外部消费者需要宿主另行同步。分辨率变化时内部资源会重新分配。
- 纹理上下文用于 `fxMidpointD3D11` 和 `fxInterpolateD3D11`。内存输入和训练采样仍用 `fxCreate`。建议在加载阶段创建上下文。
- 运行 `ctest --test-dir build -C Release --output-on-failure` 检查默认编号 0 的显卡。也可用 `.\build\Release\frayxel_texture_test.exe .\build\Release\midpoint.hlsl 1` 指定 DXGI 编号 1。完整的资源创建和逐字节对比见 [tests/texture.cpp](tests/texture.cpp)。

## 在新电脑上安装训练与评测工具

建议使用 64 位 Python 3.12。Windows PowerShell 下执行以下命令。

~~~powershell
git clone https://github.com/shiquc/Frayxel-Frame-Generation.git
cd Frayxel-Frame-Generation
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m frayxel demo data/demo
.\.venv\Scripts\python.exe -m frayxel interpolate data/demo/val/00000/a.png data/demo/val/00000/b.png outputs/mid.png
~~~

打开 `outputs/mid.png`，对照 `data/demo/val/00000/mid.png`。前者由模型生成，后者是独立渲染的参考图。命令会自动创建输出目录。重复生成数据时请使用新目录。

Linux、macOS 可以用 `python3.12 -m venv .venv` 创建环境，执行 `source .venv/bin/activate` 后使用 `python`。以下命令均假设已经激活环境。Windows 可运行 `.\.venv\Scripts\Activate.ps1`，也可以继续使用上面的解释器完整路径。

## 先验证 GPU 推理，再训练

先按上面的步骤构建 C++ 版并创建一次 `data/demo`。Python 默认使用 CPU。指定 `--backend d3d11` 可在训练、评测和插帧时共用 GPU 着色器，额外传入 `--adapter 0` 等 DXGI 序号可选择显卡。自定义构建目录可用环境变量 `FRAYXEL_DLL` 指向 DLL 的完整路径。

~~~powershell
python -m frayxel interpolate data/demo/val/00000/a.png data/demo/val/00000/b.png outputs/gpu.png --backend d3d11
python -m frayxel evaluate data/demo/val --backend d3d11 --csv runs/gpu-before.csv
python -m frayxel train data/demo/train --backend d3d11 --out runs/gpu --epochs 12
python -m frayxel evaluate data/demo/val --backend d3d11 --model runs/gpu/model.json --csv runs/gpu-after.csv
.\build\Release\frayxel.exe data\demo\val\00000\a.png data\demo\val\00000\b.png outputs\trained.png runs\gpu\model.json
python -m frayxel train data/demo/train --backend d3d11 --out runs/gpu --epochs 24 --resume
python -m unittest discover -s tests -v
~~~

GPU 训练模式通过 `fxSamples` 取回与推理共用的候选颜色和特征，每组三帧最多抽取 2048 个位置。Python / NumPy 在 CPU 上计算损失、反向传播并用 Adam 更新融合网络。光流算法固定。两个后端共用推理权重格式，续训必须沿用原检查点的光流后端。

训练可选 `--squared-weight` 和 `--flow-weight`，两者默认均为 0，需为非负有限值。前者给 Charbonnier 损失加上 RGB 均方误差，后者只在融合比两路运动补偿色的等权均值更差时追加两者的均方误差差值。这个训练参考保持不变，与第 38 轮起的 GPU 纯光流整帧输出有区别。先对单个像素的三个颜色通道求均值，再取正值。续训时自动继承检查点的权重系数，旧检查点缺失的系数按 0 处理。更换系数请另建训练目录。

~~~powershell
python -m frayxel train data/demo/train --backend d3d11 --out runs/flow-loss --epochs 8 --seed 42 --squared-weight 3 --flow-weight 1
~~~

`--pair-weight` 可选，默认 0，必须是非负有限值。此项只在训练时使用真实中间帧。把目标 RGB 投影到两路光流颜色构成的线段，投影比例作为相对评分的软标签。颜色越接近，监督越弱。任一路被屏蔽时不计此项。它不直接约束原图均值的份额，原有整帧颜色损失仍然生效。续训自动继承该系数，缺少此字段的旧检查点按 0 处理。启用时请使用支持此选项的版本续训。

~~~powershell
python -m frayxel train data/sequences/train --backend d3d11 --init-model frayxel/motion.json --learning-rate 0.00025 --squared-weight 1 --pair-weight 0.25 --epochs 2 --out runs/pair
~~~

已有 `model.json` 可直接推理。当前 D3D11 训练标识为 `d3d11-block-v5-ring24px`。旧版 GPU 检查点需在对应版本续训。第十七至十九轮 `d3d11-block-v5-ring12` 使用提交 `8bbbe8e`，第十六轮 `d3d11-block-v5-wide7` 使用提交 `6843ecc`，第十二至十五轮 `d3d11-block-v5-axial4` 使用提交 `d74a387`，第十一轮 `d3d11-block-v5-axial` 使用提交 `7af1b92`，第十轮 `d3d11-block-v5-foreground` 使用提交 `555a817`，第九轮 `d3d11-block-v5-footprint` 使用提交 `01e6cce`，第七、八轮 `d3d11-block-v5-reach` 使用提交 `a1a401a`，第六轮 `d3d11-block-v5-adaptive` 使用提交 `a884edf`，第五轮 `d3d11-block-v5-trajectory` 使用提交 `ae76f29`，第三、四轮 `d3d11-block-v5-neighbors` 使用提交 `0497609`，第二轮 `d3d11-block-v5-cross` 使用提交 `fa104ed`，首轮 `d3d11-block-v5-grid9` 使用 `ec0d04e`，`d3d11-block-v4` 使用 v0.4.0，`d3d11-block-v3` 使用开发版 `a4d4692`。升级后训练请另建目录。CPU 检查点不受影响。

### 微调已有模型

用 `--init-model` 指定同结构的推理 JSON，训练从第 1 轮开始，重新初始化 Adam 状态，并按当前后端提取样本。可用 `--learning-rate` 指定正数学习率，默认值为 0.005。下面的例子以默认 GPU 模型为起点，用较小的学习率训练两轮，随后从检查点续训到第四轮。

~~~powershell
$run = "../.test-tmp/finetune"
python -m frayxel train data/demo/train --backend d3d11 --init-model frayxel/motion.json --learning-rate 0.0001 --epochs 2 --seed 42 --out $run
python -m frayxel train data/demo/train --backend d3d11 --resume --epochs 4 --out $run
~~~

新训练目录会记录初始 JSON 的 SHA-256 和学习率。续训使用检查点保存的权重、Adam 状态与学习率，无需原始 JSON。不能同时传入 `--resume` 和 `--init-model`，续训时也不能改学习率。旧检查点缺少学习率字段时按 0.005 处理，原有后端和数据指纹校验仍生效。

### 可选的空间差分训练

`--spatial-weight` 控制相邻像素 RGB 差分损失，默认 0，须为非负有限值。启用后，训练器在同一张参考中间帧中抽取水平和垂直相邻的像素对，额外采样高对比边界。模型学习还原两端的真实颜色差，能同时惩罚模糊和虚假的边缘。该项可与运动、双向评分及时序损失一起使用。只需要原有训练三帧，不需要额外的连续镜头。

~~~powershell
python -m frayxel train data/sequences/train --backend d3d11 --init-model frayxel/motion.json --learning-rate 0.00025 --squared-weight 2 --spatial-weight 0.1 --epochs 3 --out ../.test-tmp/spatial
~~~

训练时会再遍历一次主训练集提取像素对，核对内容指纹并缓存样本。推理不增加采样或网络参数。续训自动沿用原系数，旧检查点没有此字段时按 0 处理。使用了空间差分的检查点请用支持该参数的版本续训。[第二十七轮](docs/benchmarks/BENCHMARK-v0.5-dev27.md)记录了与普通微调的对照，当前默认模型保持不变。

### 可选的时序训练

`--temporal-dir` 指向获准训练的连续镜头，`--temporal-weight` 为正数时启用。训练比较相邻生成帧在同一屏幕位置的预测误差变化。目标画面自身的运动会从差值中扣除。推理仍然只读取 A、B。省略这两个选项时沿用原训练方式。

使用 `python -m frayxel.sequences prepare` 生成的训练目录，或按 `游戏/镜头/00001/{a,mid,b}.png` 组织。每个镜头独立成目录，按原始帧号补零排序。同一镜头内编号相差 2 的中间帧才会配对，前组 B 必须与后组 A 逐像素相同。间隔大于 2 时跳过该处，不跨镜头计算。每个连续镜头至少需要五张原始帧才能形成一对。主训练目录与时序目录可以相同。不要使用验证集或测试集训练。

~~~powershell
python -m frayxel train data/demo/train --backend d3d11 --out runs/temporal --epochs 8 --seed 42 --squared-weight 3 --flow-weight 1 --temporal-dir data/sequences/train --temporal-weight 0.3
python -m frayxel train data/demo/train --backend d3d11 --out runs/temporal --epochs 12 --resume --temporal-dir data/sequences/train
~~~

续训时须再次提供同一时序数据集，损失系数由检查点继承。主数据与时序数据分别校验内容指纹。使用支持时序损失的版本续训这类检查点。

### 复现 GPU 默认权重（在 v0.4.0 标签下执行）

默认的 `motion.json` 仍来自 v0.4.0。在 main 上运行同一命令会使用新版光流重新训练，得到不同权重。

以下命令从零生成 144 组 640×360 的分层运动场景，包含镜头平移、旋转、缩放、不同速度的前景、细杆和固定文字。训练共采样 294,912 个位置，使用 16 轮优化。验证时另用未参与训练的镜头。不同 GPU、驱动和数值库可能造成权重差异。

~~~powershell
python -m frayxel.motion data/motion-train --count 144 --seed 42
python -m frayxel train data/motion-train --backend d3d11 --out runs/motion --epochs 16 --seed 42
python -m frayxel evaluate data/demo/val --backend d3d11 --model runs/motion/model.json --csv runs/motion/demo.csv
~~~

评测 CSV 的 `gpu_flow_ms` 含亮度金字塔和双向搜索，`gpu_fusion_ms` 包含重投影和像素融合。两者均使用 GPU 时间戳，时间戳无效时留空。`wall_ms` 还包含 Python 调用、通道转换、上传、同步和读回。文件解码、着色器编译、游戏渲染与显示等待均在计时范围以外。

评测还会从真实中间帧提取灰度 Canny 边缘（阈值 60、140），用 5×5 方形核扩展 2 像素。`edge_pixels` 表示覆盖像素数，`frayxel_edge_mae` 是覆盖区内 RGB 各通道的平均绝对误差，取值 0 到 255，越低越好。无边缘时该项留空。汇总按实际覆盖像素数加权。该指标包含轮廓和纹理，不能单独判断遮挡。参考帧只参与评测。

## 用自己的画面

~~~shell
python -m frayxel interpolate A.png B.png outputs/mid.png
python -m frayxel interpolate A.png B.png outputs/flow.png --flow-only
~~~

输入需同尺寸，8 位 RGB 或 RGBA，长宽分别为 32 到 16384 像素。读取 RGBA 时会丢弃透明通道。输出为 RGB PNG。选择同一镜头、连续时间的画面，跨镜头请跳过插帧。CPU 和无参数的 `load_model()` 使用 `frayxel/starter.json`。EXE、D3D11 命令行及 `D3D11.interpolate` 默认使用 `frayxel/motion.json`。显式传入权重时以传入文件为准。

~~~python
from frayxel import interpolate, load_model
from frayxel.data import read_rgb, write_rgb

model = load_model()
a, b = read_rgb("A.png"), read_rgb("B.png")
mid = interpolate(a, b, model)
write_rgb("outputs/mid.png", mid)
~~~

内存接口接收和返回 H×W×3 的 RGB uint8 NumPy 数组。直接调用 OpenCV 读取图片时留意 BGR 通道顺序。

## 训练和对比

[v0.5 第四轮融合对照](docs/benchmarks/BENCHMARK-v0.5-dev4.md)记录了评分缩放实验。默认权重沿用 v0.4.0。可单独导出实验权重并检查相对纯光流的逐帧收益。

~~~powershell
$work = Join-Path (Resolve-Path ..) ".test-tmp/fusion-review"
python -m frayxel scale-model frayxel/motion.json "$work/soft.json" --scale 0.75
python -m frayxel evaluate data/demo/val --backend d3d11 --model "$work/soft.json" --csv "$work/scores.csv" --maps "$work/maps"
~~~

模型输出文件和图像目录需使用新路径。CSV 中 `fusion_gain_db` 为融合相对纯光流的 PSNR 差值，`fusion_vs_flow` 根据未舍入的结果判断胜负。`fusion_excess_mse` 为相对纯光流逐像素超出的 RGB 均方误差，改善的像素记 0，按全部像素平均，单位为 8 位色阶的平方。训练使用归一化颜色，评测使用量化后的输出。可选的 `--maps` 在每组相对目录保存 `fusion.png`。青绿色表示融合的逐像素 RGB 平均绝对误差更低，橙色表示纯光流更低。差值达到 12 色阶时颜色饱和。图像使用绝对误差，PSNR 使用平方误差，两者可能给出不同的排序。

~~~shell
python -m frayxel evaluate data/demo/val --csv runs/starter.csv
python -m frayxel train data/demo/train --out runs/demo --epochs 12 --seed 42
python -m frayxel evaluate data/demo/val --model runs/demo/model.json --csv runs/demo/val.csv
python -m frayxel interpolate A.png B.png outputs/custom.png --model runs/demo/model.json
python -m unittest discover -s tests -v
~~~

`demo` 默认创建 100 组 256×144 画面，80 组训练、20 组验证，固定种子 42。起始权重采用上述训练命令生成。对比指标包括原图均值、光流对齐后等权混合、学习式融合的 RGB PSNR。汇总值按全部像素的均方误差计算。计时为单对图片的 CPU 推理耗时，含光流与合成，排除读写、加载权重和显示。不同平台的 OpenCV、浮点优化和线程调度可能带来差异。

### 校准融合权重

`scale-model` 可同时调整位移输入和融合评分，输出为独立推理模型。例如复测第十八轮候选时使用以下参数。

~~~powershell
python -m frayxel scale-model frayxel/motion.json ../.test-tmp/calibrated.json --scale 1 --motion-scale 1.3 --score-bias -0.25
~~~

`--motion-scale` 默认为 1，乘到第一层对应位移长度的权重行。它作用于已归一化、截断的位移特征，不改变光流本身。`--scale` 先乘到两路有效评分，随后加上 `--score-bias`（默认 0）。负偏置会提高原始两帧均值在融合中的权重。被屏蔽的候选依然无效。校准在导出时完成，无需修改 GPU 着色器或重新训练。导出的 JSON 保留来源文件的 SHA-256 和本次参数。

### 独立测试候选着色器

在[交替测速](docs/benchmarks/BENCHMARK-v0.5-dev2.md#复测)命令上增加 --candidate-shader 可直接比较两份 HLSL。省略时使用项目内的 midpoint.hlsl。--candidate 单独指定候选模型，默认使用 motion.json。以下示例使用同一套默认权重，pairs 下每组含 1920×1080 的 a.png 和 b.png。

同档比较时，亮度精度需要在两侧分别指定。全 8 位使用 `--baseline-luma8 --candidate-luma8`，混合精度使用 `--baseline-luma-mixed --candidate-luma-mixed`。省略对应一侧的精度参数时，该侧使用半精度亮度。

~~~powershell
$work = "../.test-tmp"
python -m frayxel.benchmark "$work/pairs" --baseline-shader frayxel/midpoint.hlsl --baseline frayxel/motion.json --candidate-shader "$work/candidate.hlsl" --csv "$work/ab.csv"
~~~

### 评估纯光流融合的收益上限

使用第 42 轮或更新的 Release DLL，每组输入包含 a.png、mid.png 和 b.png。在 D3D11 上以八候选全 8 位读取纯光流候选，并核对复算颜色和实际输出。真实中点只用于离线评估。

~~~powershell
python -m frayxel.flow_oracle ../.test-tmp/triplets ../.test-tmp/flow-bounds.csv --samples 24576 --seed 43
~~~

CSV 分整帧与运动边缘，分别列出仅改变方向权重、仅改变原图均值占比、同时改变三种颜色权重时能消除的平方误差比例。三者共享同一个基准，不能相加。无误差时百分比留空。计算方法和限制见[第 43 轮报告](docs/benchmarks/BENCHMARK-v0.5-dev43.md)。

### 评估局部运动修正

使用与上节相同的三帧目录和 Release DLL。以下命令抽取完整 4×4 区块，逐步扩展对称采样范围，比较逐像素、2×2 和 4×4 共享选择的误差下限。

~~~powershell
python -m frayxel.shift_oracle ../.test-tmp/triplets ../.test-tmp/shift.csv --blocks 1024 --seed 4500
~~~

加上 `--candidate-shader 路径/shift2.hlsl` 可同时比较实验着色器与纯光流在整帧找回和丢失的边缘像素。该参数可省略。各半径行共享相同的整帧计数，不能累加。半径 1 的行另列出双路失配处在五种位置上的颜色覆盖情况。字段解释和局限见[第 45 轮报告](docs/benchmarks/BENCHMARK-v0.5-dev45.md#复测)。

### 复测邻域运动能覆盖多少失配

沿用上一节的三帧目录和常规 Release DLL。使用相同的样本顺序、种子和区块数，工具会复原上一节五个采样位置都找不到接近颜色的像素，再分别检查只用中心、增加 8 像素邻域和再增加 16 像素邻域的结果。

~~~powershell
python -m frayxel.grid_oracle ../.test-tmp/triplets ../.test-tmp/grid.csv --blocks 1024 --seed 4500
~~~

CSV 中的 `covered_pct` 表示上述固定失配像素中至少有一个可用颜色的比例。`paired_saved_pct` 和 `any_saved_pct` 允许离线查看真实中点，按块选择端点均值或再允许单侧颜色。后两列是全部抽样点的平方误差收益上限。实验版需要配套 DLL，详见[第 46 轮报告](docs/benchmarks/BENCHMARK-v0.5-dev46.md)。

### 复测第 44 轮轻量 AI

准备有训练许可的 `games`、`maze`、`maze120`、`synthetic` 四个分区，每个样本目录下放 a.png、mid.png 和 b.png。用独立的新目录接收权重和着色器。下例的计时输入为 48 对 1080p 图片，每对各有 a.png 和 b.png。

~~~powershell
$env:FRAYXEL_DLL = (Resolve-Path build/Release/frayxel_gpu.dll).Path
$work = "../.test-tmp"
python -m frayxel.fallback "$work/mix" "$work/ai44"
python -m frayxel.benchmark "$work/pairs" --baseline-shader frayxel/midpoint.hlsl --candidate-shader "$work/ai44/fallback.hlsl" --baseline frayxel/motion.json --baseline-luma8 --candidate-luma8 --csv "$work/ai44/perf.csv"
~~~

网络参数已写入实验着色器的 `FX_FLOW_ONLY` 分支。看计时表的 `flow` 行，`ai` 行仍走原有模型。超过内置性能预算时工具会在写完 CSV 后以状态码 1 退出。连续画质复测见[第 44 轮报告](docs/benchmarks/BENCHMARK-v0.5-dev44.md#复测)。

### 评估按块选择两种模式的收益上限

[第三十六轮实验](docs/benchmarks/BENCHMARK-v0.5-dev36.md)使用同一份 motion.json，分别运行默认和性能着色器。先构建 Release，确保 DLL 旁的 midpoint-performance.hlsl 和当前源码来自同一次构建。输入目录按镜头和帧号组织，每组包含 a.png、mid.png 和 b.png。

~~~powershell
python -m frayxel.block_oracle ../.test-tmp/triplets ../.test-tmp/blocks.csv
~~~

工具按 4×4 区块比较两种输出对真实中点的 RGB 平方误差和。每帧按收益降序选取最多 1%、5%、10% 的块，向上取整，只计切换到默认模式后误差下降的块。CSV 按镜头及整体汇总。default_win_pct 和 fast_win_pct 以全部块为分母，剩余为平局。saved_pct 表示自由选块能消除的性能模式误差占比，top5_share_pct 表示 5% 预算能拿到的收益占全部可消除误差的比例。分母为零时留空。真值只参与离线评分，实际运行时无法照此选块。

### 快速生成类 3D 公路回归镜头

无需下载素材。以下命令生成高速转弯、前车变道和密集护栏三个镜头，每段 16 组三帧。画面按 60 Hz 仿真步长分别渲染，参考帧与两端输入共享场景和时间轴。第二条命令需要构建 Release，比较纯光流、默认 AI 与自己的候选模型。修改输出路径以重复生成，已有目录不会被覆盖。

~~~powershell
python -m frayxel.road ../.test-tmp/road-check --width 1280 --count 16 --seed 927
python -m frayxel.sequences compare ../.test-tmp/road-check --candidate ../.test-tmp/trained/model.json --csv ../.test-tmp/road-check.csv
~~~

宽度支持 320 到 1920 的 16 倍数，固定 16∶9。每段支持 1 至 32 组。不同种子仍属于同一种自绘场景，仅用作开发回归，不能替代独立游戏验收。

### 检查重复立柱的光流错配

需要 D3D11 Release DLL。以下命令分别评测原始立柱与明暗交替的立柱。默认渲染 16 个相同的中间时刻，比较 30、60、120 FPS 输入。可用 `--count 3 --width 960` 快速预检。输出目录内的临时着色器在测试结束时清理。

~~~powershell
python -m frayxel.posts ../.test-tmp/uniform.csv
python -m frayxel.posts ../.test-tmp/alternating.csv --alternate
~~~

按真实投影位移是否达到 24 像素分组。CSV 分别记录同柱、相邻柱、其他柱、未命中立柱的像素数及平均端点距离。明暗交替只用于诊断。详见[第三十轮](docs/benchmarks/BENCHMARK-v0.5-dev30.md)。

要检查正确运动有没有进入精细搜索，运行 `python -m frayxel.post_trials ../.test-tmp/coverage.csv`。工具统计实际选中位移、局部候选、完整候选和补齐四角后的同柱命中数与端点距离不超过 3 像素的数量。各列除以同一行的 pixels 得到比例。这里只看网格原始位移，详见[第三十一轮](docs/benchmarks/BENCHMARK-v0.5-dev31.md)。

### 分批导入连续镜头

首批按[连续帧导入说明](docs/benchmarks/BENCHMARK-v0.5-dev.md#导入自己的连续帧)准备互相独立的训练、验证和测试游戏。以后可以只增加一个分区。用 `--reference-lock` 传入上次生成的清单，多个独立批次可重复指定这个选项。

~~~powershell
$work = "../.test-tmp/my-v05"
python -m frayxel.sequences prepare "$work/new-shots.json" "$work/extra" --reference-lock "$work/split/frayxel-sequences.lock.json"
~~~

新目录只写本批三帧。新清单的 `reference_shots` 继承历史游戏、镜头、分区、帧号范围和 RGB 指纹，下次可以直接引用这份清单。原始来源与授权说明仍需保存各批次的完整清单。工具会拒绝同一游戏跨分区、重用已有镜头编号，以及跨分区出现完全相同的 RGB 帧。已有游戏新增镜头时，沿用游戏 ID 和分区，另取镜头 ID。改名后裁切或重新编码的近似重复，以及同一段录像中的相邻镜头，仍需人工核查。

### 连续帧运动边缘评测

在[连续帧数据](docs/benchmarks/BENCHMARK-v0.5-dev.md#导入自己的连续帧)的验证分区比较候选着色器。省略 `--baseline-shader` 或 `--candidate-shader` 时，对应一侧使用项目内的着色器。

~~~powershell
$work = "../.test-tmp"
python -m frayxel.sequences compare "$work/split/val" --candidate-shader "$work/candidate.hlsl" --candidate frayxel/motion.json --csv "$work/edges.csv"
~~~

`moving_edge_pixels` 统计同时满足以下两个条件的位置，按帧累加。

- A 与 B 在该位置至少有一个 RGB 通道相差超过 12 色阶。
- 真实中间帧的灰度 Canny 边缘（阈值 60 和 140）在以该位置为中心的 5×5 区域内。

`moving_edge_mae` 是这些位置上预测与参考之间的 RGB 平均绝对误差，按像素数加权，没有符合条件的像素时留空。所有方法共用参考边缘。亮度变化也可能入选，同色前景移动可能漏选，建议同时查看时序误差和原始画面。

同一镜头内，相邻两张真实中间帧各自的运动边缘区域取并集，包含刚出现和刚消失的边缘。`moving_edge_transition_pixels` 累加每次过渡的并集像素数，重叠部分每次只计一次。`moving_edge_temporal_mae` 在这些固定屏幕位置计算两次有符号 RGB 预测误差之差的绝对值，按所有入选像素和通道取均值。没有有效过渡像素时留空。该指标可辅助定位边缘闪烁，也会反映运动物体上的空间误差，不能直接等同于主观闪烁程度。

### 双向候选诊断

~~~powershell
python -m frayxel.candidates data/demo/val --csv ../.test-tmp/candidates.csv --samples 32768 --seed 42
~~~

这个离线工具在 GPU 上抽取修正后的候选，再用 Python 计算融合误差与可达下界。两路候选均未被屏蔽、且各自与真实中间帧的 RGB 平均绝对误差都超过 24 色阶时，计为双路失配。该阈值仅用于诊断。双路失配也可能来自重复纹理或快速运动，不能直接当作遮挡区域。

| CSV 列 | 含义 |
|---|---|
| `both_miss_pixels` | 抽样位置中双路失配的数量 |
| `both_miss_error_pct` | 双路失配位置贡献的融合平方误差占全部融合平方误差的百分比 |
| `both_miss_floor_pct` | 仅在双路失配位置，用三种现有颜色做最优凸组合仍无法消除的平方误差占该处融合平方误差的百分比 |
| `pair_oracle_gain_pct` | 固定原图均值权重，借助真实中间帧逐像素选择两路光流权重时，最多可消除的融合平方误差百分比 |
| `pair_equal_gain_pct` | 固定原图均值权重，将剩余权重平均分给两路有效光流后的融合平方误差降幅，负值表示回退 |
| `flow_rmse` | 两路运动补偿色等权均值的采样 RMSE，单位为 8 位色阶 |
| `gain_lt8_pct` | 两个方向中较大的估计位移小于 8 像素时，对总平方误差降幅的贡献 |
| `gain_8to32_pct` | 位移在 [8, 32) 像素时的贡献 |
| `gain_ge32_pct` | 位移不小于 32 像素时的贡献 |

两项 `pair_` 指标以默认网络公式在全部抽样位置的融合平方误差为分母，零误差时留空。任一路被屏蔽时保持原分配。等分两路仍保留原图均值权重。最优值依赖真实中间帧，仅用于估算改善空间。工具通过 GPU 抽样后用 Python 复算融合，无法反映仅改动 HLSL 的 `compose` 输出逻辑。评测第 38 轮纯光流请用整帧评测或连续镜头对比。

各区间用区间内两路等权均值的平方误差减去融合平方误差，再除以所有采样位置的两路等权均值平方误差并乘 100。三列相加得到总体相对降幅，负值代表融合增加误差。使用候选携带的估计位移，包含被屏蔽位置，不能视为真实物体速度。样本使用量化输出前的浮点 RGB，与整帧 PNG 指标可能不同。

百分比的分母为零时留空。比较不同模型时使用相同的三帧组、样本数、顺序和种子。着色器变化可能改变失配像素的集合。

### 固定高速失配位置做对照

着色器改变后，同一像素的估计位移和失配状态都可能改变。用 `--baseline-shader` 指定基准，按基准筛选位置，并用同一模型在两份着色器上比较。下面使用项目内着色器作为基准，测试本地副本。

~~~powershell
python -m frayxel.candidates data/demo/val --baseline-shader frayxel/midpoint.hlsl --shader ../.test-tmp/candidate.hlsl --samples 32768 --seed 42 --csv ../.test-tmp/fixed.csv
~~~

- `baseline_fast_misses` 为基准双路失配且至少一个方向的估计位移达到 32 像素的采样数。这个范围与上表的高速区间一致，独立于光流搜索门槛。
- `baseline_fast_miss_rmse` 和 `fixed_fast_miss_rmse` 为两版在这些相同位置上的融合 RMSE，单位为 8 位色阶。即使新版将这些像素判为低速或不再失配，仍计入对照。
- `fixed_fast_miss_gain_pct` 为这些位置的融合平方误差相对基准的下降百分比。汇总时先累加误差再计算。没有入选位置时只有数量列写 0，其余三列留空。

上述固定位置指标不包含新出现的失配。指定 `--baseline-shader` 后，工具还会逐位置比较两个版本在**所有位移区间**的双路失配状态。

| CSV 列 | 计数范围 |
|---|---|
| `both_valid_pixels` | 新旧两版的两路候选都未被屏蔽 |
| `resolved_misses` | 在两版均有效的位置，旧版双路失配，新版至少一路达到误差阈值以内 |
| `new_misses` | 在两版均有效的位置，旧版至少一路达到阈值以内，新版双路失配 |
| `misses_now_masked` | 旧版双路失配，而新版至少一路被屏蔽 |
| `misses_now_unmasked` | 旧版至少一路被屏蔽，而新版双路失配 |

失配总数的变化等于新增减去消除，再加上解除屏蔽后失配的数量，减去因屏蔽退出统计的数量。跨过 24 色阶阈值不代表最终融合颜色一定改善，需同时检查融合 RMSE 与整帧指标。

### 按运动轨迹偏差拆分误差

指定 `--baseline-shader` 时，诊断还会用基准着色器为每个位置分组。对于输出位置 p、对应源位置 q 和源位置上的位移 v，轨迹偏差为 q + v/2 到 p 的距离，单位为像素。两个方向分别判断。该几何量只能说明轨迹是否经过输出位置，不能保证匹配的是同一物体。

| CSV 列 | 基准分组 |
|---|---|
| `gain_0_offtrack_pct` | 两路均有效，偏差均不超过 1 像素 |
| `gain_1_offtrack_pct` | 两路均有效，恰有一路超过 1 像素 |
| `gain_2_offtrack_pct` | 两路均有效，两路都超过 1 像素 |
| `gain_masked_pct` | 至少一路被屏蔽，含受保护的 HUD |

各组计算基准与候选的融合平方误差之差，统一除以基准在全部采样位置上的融合平方误差，乘以 100。正数表示改善，四列之和为相对基准的总降幅。分母为零时留空。与按位移区间的三列相比，这四列的对照是基准着色器的 AI 输出。

### 高速区域的往返一致性

指定 `--baseline-shader` 时，CSV 末尾还会列出以下指标。先按基准两路最终位移的较大值筛选超过 24 像素的采样点。对每个方向，从源位置沿位移 v 到达另一帧，再读取该处反向位移 u。归一化往返偏差为 ‖v + u‖ / (1 + 0.1 × ‖v‖)。两路都未被屏蔽且两路偏差都大于 1 时，记为双向不一致。

| CSV 列 | 含义 |
|---|---|
| `baseline_over24_pixels` | 基准位移超过 24 像素的采样数，包含被屏蔽的位置 |
| `baseline_cycle_fail_pixels` | 上述采样中双向不一致的数量 |
| `cycle_fail_error_pct` | 双向不一致位置占基准高速区域融合平方误差的百分比 |
| `fixed_cycle_fail_gain_pct` | 在同一批基准不一致位置上，候选相对基准的融合平方误差降幅，负值表示回退 |

合计行先累加平方误差再求比例，分母为零时留空。这里使用融合前提取的最终运动特征，和精细搜索的初始预测位移可能不同。往返不一致也可能来自重复纹理或越界，不能据此认定真实遮挡。实测见[第二十六轮](docs/benchmarks/BENCHMARK-v0.5-dev26.md)。

### 自备数据

每个目录放一组三帧，文件名固定。顶层目录可以有任意层级，示例如下。

~~~text
data/game/
  train/
    track01/0001/a.png
    track01/0001/mid.png
    track01/0001/b.png
  val/
    track02/0001/a.png
    track02/0001/mid.png
    track02/0001/b.png
~~~

取等时间间隔的三张真实帧，例如 120 FPS 素材中的第 0、1、2 帧。中间帧只作为训练标签和评测参考。先按镜头或关卡划分训练集和验证集，再切成三帧组，避免相邻画面泄漏。建议覆盖快速转向、遮挡、雨雪、细线、字幕和静态准星。去除切镜、掉帧、重复帧和已插帧素材。

训练每组抽取约 1000 个均匀像素，另外抽取至多约 1000 个有明显变化的像素。特征预计算后缓存在内存，训练集很大时先用一个子集验证。当前实现采用 NumPy 在 CPU 上训练融合层，光流部分固定。

### 换电脑续训

- **只推理**时克隆仓库即可使用起始权重。自训模型只需要额外复制 `model.json`。
- **继续训练**时使用相同代码版本，复制同一训练集及 `runs/demo/checkpoint.npz` 到新电脑，保留样本相对目录和文件名。默认合成集也可在新电脑用相同参数重新生成。
- 每个 epoch 结束时原子替换检查点，保存权重、Adam 状态、步数、随机种子和数据指纹。续训从最近完成的 epoch 开始，`--epochs` 表示累计目标轮数，随机种子沿用检查点。数据指纹不匹配时训练会停止。
- `data/`、`runs/` 和 `outputs/` 都已加入 Git 忽略列表。通过自己的文件同步方式传输数据集和训练状态。每台电脑使用独立的实验目录。

~~~shell
python -m frayxel train data/demo/train --out runs/demo --resume --epochs 24
python -m frayxel evaluate data/demo/val --model runs/demo/model.json --csv runs/demo/val-24.csv
~~~

## 算法

1. CPU 调用 OpenCV DIS Fast。D3D11 在 [midpoint.hlsl](frayxel/midpoint.hlsl) 中实现分层块匹配，在最多六级亮度金字塔上从粗到细搜索，每个 4×4 块保存一对正反向运动矢量。两种光流实现会得到不同的位移。
2. 在目标时间反向查找两个源像素。CPU 用源帧光流估计初值并修正一次，GPU 用另一帧光流估计初值并按源帧光流修正两次。若初始轨迹在源帧内、位移更大且中点误差相近，GPU 可选回初始位置。随后计算颜色差、双向一致性、重投影误差、位移及越界情况。
3. 两个方向共享同一个 8 → 12 → 1 的微型网络，共 121 个可训练参数。每一侧的分数和原图平均候选的固定分数共同经过 softmax，越界的源像素被屏蔽。D3D11 推理复用两个方向相同的颜色差项。若两侧运动补偿色与原图平均色三者完全相同，直接输出该颜色。
4. 用三组权重混合两个运动补偿结果和原图均值。损失为 Charbonnier，优化器为 Adam。CPU 推理按 64 行分块，GPU 计算着色器按 8×8 线程组调度。

v0.3 的 HLSL 用相邻四个块和中心块的分量中值约束粗层位移，结合运动幅度调整匹配惩罚，减少快速转向时重复图案被误判为静止的情况。开启融合时，若两帧相同位置均接近白色且颜色变化小，并且上下左右至少有一个相同位置的邻点在两帧均达到 95% 白色亮度（三通道分别判断），就屏蔽运动补偿，保留两帧原位置的均值。训练采样共用这条规则。纯光流模式仍输出两侧重投影的均值。

这条规则可保护部分白色准星和文字，也可能误判雪地、高光等区域，无法覆盖全部彩色或透明 HUD。网络只能为候选像素分配权重。光流丢失的细线、两端都不可见的区域、快速遮挡和半透明粒子仍可能出现重影或局部拉伸。

### v0.5 开发版的运动搜索

各层先比较零位移。如果采样位置的亮度匹配误差为零，该方向直接返回零位移。其余情况继续搜索。

最粗层整数搜索的最佳代价超过 1 时，再比较最佳位置周围八个半像素偏移。在长边大于 100 且不超过 200 像素的非最粗层，如果预测位移长度小于 3 像素、局部搜索后的代价仍大于 2，就在以零位移为中心、半边长为 8 像素的正方形边界尝试 16 个位移。这里的距离均为当前层的像素数。

当运动边界两侧速度不同时，上一级光流的插值可能两边都对不上。除最粗层和 9 点精细层外，各层额外从上一级四个对角区域取样，将各自位移放大两倍，与局部搜索结果一起比较。当前层长边超过 400 像素时，若候选位移长度比预测值大 1 像素以上，降低它偏离预测值的惩罚。

13 点层完成局部搜索后，如果最佳代价大于 1，四个对角采样点沿两轴距插值单元中心的距离从 1.5 个网格间距增加到 2 个。四个方向共用同一个判断，避免先比较的方向改变其他方向的搜索范围。

9 点精细层在预测位移取整后比较中心及上下左右，再分别比较上一级最近网格点及插值单元对角点的位移。每个候选仍比较 9 个亮度样本。

长边超过 400 像素且有上一级光流时，最细层在每个方向使用 9 个采样点。上一级传来的预测位移换算到本层后，若长度超过 24 像素，除中心点外，沿横纵轴各取正负 12 像素处的点，另取横纵偏移均为正负 7 像素的四个对角点。其余情况使用间距 3 像素的 3×3 网格。零位移和其他候选使用相同的采样布局。其余层按当前层尺寸选择匹配方式，长边超过 400 像素用 13 点交错采样，否则用 25 点。重新构建可同步独立程序目录的着色器。

### v0.4 的遮挡边缘修正（历史版本）

粗层用 5×5 的 25 个点确定大范围运动。长边大于 400 像素且已有粗层位移时，最细一级在相同区域交错采样 13 个点，保留中心和四角。DLL 在初始化时加载两套搜索着色器，按金字塔层选择，避免在每次匹配时判断取样方式。纯光流和 AI 模式都对符合固定白色笔画条件的像素保留原位置均值。

中间帧像素位于 p。若一个物体匀速运动，A 帧中的位置 q 对应 B 帧中的位置就是 2p − q。正向和反向的光流会各给出一条运动轨迹。在车辆边缘，一条可能跟着车辆走，另一条可能跟着背景走。

HLSL 的 `repairPair` 比较两条轨迹各自两端的颜色差，以及原先两个候选之间的颜色差。只有一个方向明显更一致、且两端都在画面内时，才用它预测的颜色部分修正另一侧。两个方向都不可靠时降低修正幅度。亮色 HUD 掩码继续生效。训练采样、纯光流和 AI 模式共用修正后的候选，CPU DIS 参考版保持原样。该几何关系只适用于中点，推广到其他时间点需要重新计算。

## v0.3.0 验证结果

在 NVIDIA T600 Laptop GPU 上使用三段独立渲染的 1280×720 合成 3D 镜头，每段 29 组三帧。仅用 A、B 插帧，再与真实时间点的渲染结果比较。按 RGB 总均方误差计算 PSNR，单位为 dB，越高越好。这些镜头也用于调整光流参数，不能代表未见过的游戏。

| 场景 | v0.2 默认 | v0.3 纯光流 | v0.3 默认 | v0.3 重新训练 |
| --- | ---: | ---: | ---: | ---: |
| 快速转向 | 26.465 | 27.140 | 27.495 | 27.377 |
| 车流 | 33.104 | 32.769 | 33.171 | 33.129 |
| 遮挡 | 31.964 | 31.501 | 32.009 | 31.950 |

重新训练使用 80 组合成训练样本、D3D11 特征和 12 轮优化。它在 20 组合成验证集上达到 16.662 dB，高于原权重的 16.591 dB，但三段 3D 镜头全部略退，因此保留原权重。固定白色准星在这 20 组中的平均通道绝对误差由 v0.2 的 48.96 降至 0，抗锯齿文字覆盖区由 38.92 降至 38.07（8 位色值）。

原生 C++ 接口对同一批 87 对图像交替测试两条路径，每段预热 8 次，重复 3 轮。全部 261 次逐字节一致。计时均为主机端经过时间，单位为 ms。

| 调用范围 | 中位数 | P95 |
| --- | ---: | ---: |
| 纹理直连，仅 CPU 提交 | 0.071 | 0.087 |
| 纹理直连，提交至 GPU 完成 | 1.919 | 3.016 |
| 内存输入，上传至读回完成 | 4.159 | 5.330 |

直连计时从输入已驻留显存开始，使用 D3D11 事件查询等待完成，核对结果的读回放在计时外。内存路径从 CPU 端 RGBA8 开始，到输出回到 CPU 为止。两条路径的输入、输出位置不同，差值包括数据传输和同步方式的影响。数字不包含游戏渲染、等待下一帧、显示队列或屏幕扫描，不能据此推算输入延迟。

## 开发顺序

OptiScaler 接入已在独立项目完成。Frayxel 近期优先优化光流，重点检查前景与背景交界处的运动估计和粗层搜索。模型训练保留为长期方向。近期结果见 [dev12 光流搜索与运动边界](docs/benchmarks/BENCHMARK-v0.7.0-dev12.md)和 [dev11 单侧取色 GPU 实测](docs/benchmarks/BENCHMARK-v0.7.0-dev11.md)。[开发路线](ROADMAP.md)收录了早期评测与后续计划。当前开发包仍为 v0.7.0-dev5。
