# 命令行与 D3D11 纹理

[返回手册](../reference.md) · [接入指南](../integration.md)

## 双帧命令行快速开始

命令行程序由源码构建，位于构建目录的 Release 子目录。实时 SDK 分发包只包含库和接入示例。

~~~powershell
.\build\Release\frayxel.exe A.png B.png outputs\mid.png --multiplier 2 --luma8
.\build\Release\frayxel.exe A.png B.png outputs\triple.png --multiplier 3 --luma8
.\build\Release\frayxel.exe A.png B.png outputs\quad.png --multiplier 4 --luma8
.\build\Release\frayxel.exe A.png B.png outputs\five.png --multiplier 5 --luma8
.\build\Release\frayxel.exe A.png B.png outputs\six.png --multiplier 6 --luma8
~~~

|倍率|插值时刻|以上命令的输出|
|---|---|---|
|2×|1/2|`mid.png`|
|3×|1/3、2/3|`triple-1.png`、`triple-2.png`|
|4×|1/4、1/2、3/4|`quad-1.png`、`quad-2.png`、`quad-3.png`|
|5×|1/5、2/5、3/5、4/5|`five-1.png` 至 `five-4.png`|
|6×|1/6、2/6、3/6、4/6、5/6|`six-1.png` 至 `six-5.png`|

显式指定 `--multiplier` 使用纯光流，可与 `--performance`、`--luma8` 或 `--luma-mixed` 搭配，不能传模型文件。省略倍率时默认使用 2× 融合模型，`--flow-only`、`--half-flow`、`--pixel-art` 或 `--wide-motion` 会改用纯光流。升级时请同步替换 EXE 和 DLL。标准及性能模式的全部倍率都已预编译，开发包无需外置 HLSL。建议解压到新目录，避免旧版同名 HLSL 覆盖内置版本。

~~~python
from frayxel.gpu import D3D11

with D3D11(luma8=True) as gpu:
    frames = gpu.interpolate_batch(a, b, 4)  # uint8 RGB, (3, H, W, 3)
    print(gpu.embedded_shaders, gpu.timing.flow_ms, gpu.timing.fusion_ms)
~~~

在 D3D11 宿主中，为每个中间帧准备一张独立的输出纹理。使用下方的 `fxCreateD3D11` 建立上下文后，可按以下方式提交整批。返回成功表示已提交命令，按 A、三个输出、B 的顺序使用画面。

[v0.6.13-dev3 游戏快测与显存预算](../benchmarks/v0.6/BENCHMARK-v0.6.13-dev3.md)在 D3D12 和 Vulkan 中集中分配每个槽的临时图像显存。旧入口继续可用。需要限制临时图像用量时可改用 `fxCreateBudgetedD3D12` 或 `fxCreateBudgetedVulkan`，最后一个参数为字节数，0 表示不限额。

[v0.6.13-dev2 动态纹理与稳定性实测](../benchmarks/v0.6/BENCHMARK-v0.6.13-dev2.md)增加 D3D12 和 Vulkan 的三槽绑定。宿主可以逐批更换输入、输出及 SDR 分辨率，原有录制函数继续使用槽 0。换绑前传入该槽上次提交的完成栅栏，返回 1 表示仍在忙，可改用其他空闲槽。更换交换链前先释放所有引用旧图的槽。开发包内运行 `sdr_d3d12.exe 0 --stress 0` 或 `sdr_vk.exe 0 --stress 0` 可快速自检，最后的 0 改为 600 可运行十分钟。

[v0.6.10 至 v0.6.13 接口与实测](../benchmarks/v0.6/BENCHMARK-v0.6.13.md)覆盖 10 位 SDR 和三个原生后端。图片命令行和 Python 继续使用 D3D11。宿主可按需链接独立的 [D3D12](../../native/frayxel_d3d12.h) 或 [Vulkan](../../native/frayxel_vk.h) 开发库。默认构建只启用 D3D11。源码构建可用 `-DFRAYXEL_D3D12=ON` 或 `-DFRAYXEL_VULKAN=ON` 单独启用附加后端，或用 `-DFRAYXEL_NATIVE_SDR=ON` 同时启用。D3D12 需要 DXC，Vulkan 需要支持 SPIR-V 的 DXC 和 Vulkan SDK。

D3D11 宿主可在分配纹理前调用 `fxQueryFormatD3D11`。例如，RGB10A2 输入输出均需要时，检查 `DXGI_FORMAT_R10G10B10A2_UNORM` 返回的标志是否同时包含 `FX_SDR_INPUT` 和 `FX_SDR_OUTPUT`。库不会自动降到 8 位。

~~~cpp
ID3D11UnorderedAccessView* outputs[] = {quarter, middle, threeQuarters};
if (fxInterpolateD3D11(fx, a, b, 4, outputs, 3))
    throw std::runtime_error(fxLastError());
~~~

内存接口 `fxInterpolate` 需要连续的 `(倍率 - 1) × 宽 × 高 × 4` 字节输出缓冲。所有接口见 [frayxel.h](../../native/frayxel.h)。[首轮测试](../benchmarks/v0.6/BENCHMARK-v0.6-dev1.md)记录分时刻画质、时间反转、2× 回归和整批 GPU 耗时。

v0.7.5 起，实时 V2 另有[任意时刻插帧](../integration.md#任意时刻插帧)入口，可一次传入最多五个非等距时刻。下面的双帧接口仍使用固定倍率。

[v0.6.9 纹理按需生成](../benchmarks/v0.6/BENCHMARK-v0.6.9.md)允许宿主在提交前跳过赶不上显示的时刻。比如 4× 只需要 3/4 帧时，仅需为该时刻提供一张输出纹理。

~~~cpp
ID3D11UnorderedAccessView* selected[] = {nullptr, nullptr, threeQuarters};
if (fxInterpolateSelectedD3D11(fx, a, b, 4, selected, 3))
    throw std::runtime_error(fxLastError());
~~~

始终传入倍率减一项，保留原来的时间顺序。至少一项非空。所有时刻都来不及时，宿主直接跳过调用。原有 `fxInterpolateD3D11` 仍要求传齐输出。库不判断显示期限，也不会取消已提交的工作。

[v0.6.8 内存传输实测](../benchmarks/v0.6/BENCHMARK-v0.6.8.md)覆盖连续插帧、CPU 回读和显存占用。若输入依次为 A、B、C、D，首批传 A 和 B，后续只上传新到的一张。每批仍独立估计两帧之间的运动。

~~~python
with D3D11(luma8=True, half_flow=True) as gpu:
    ab = gpu.interpolate_batch(a, b, 4)
    bc = gpu.interpolate_next(c, 4)
    cd = gpu.interpolate_next(d, 4)
~~~

C 接口先用 `fxInterpolate` 或 `fxInterpolateRGB`，再调用 `fxInterpolateNext` 或 `fxInterpolateNextRGB`。输入始终是 RGBA8，新接口只需传入新帧。输出格式由本次调用决定。一个上下文只保留最近一张末帧，允许更改倍率。跳转、换源、尺寸变化、模型调用、特征采样或传输失败后，请重新提交一对原帧。纹理直连仍由宿主管理两张输入。

[v0.6.7 高分辨率实测](../benchmarks/v0.6/BENCHMARK-v0.6.7.md)提供可选的半分辨率光流。1440p 或 4K 下需要降低 GPU 耗时时，可用 `--multiplier 4 --luma8 --half-flow`。运动估计的宽高各减半，合成仍直接读取全分辨率输入。再加 `--performance` 可省去半像素校正。细线、小物体和运动边缘可能出现更多误差，默认关闭。

Python 使用 `D3D11(luma8=True, half_flow=True)` 配合 `interpolate_batch` 或 `interpolate(..., flow_only=True)`。C 接口用 `fxSetHalfFlow(fx, 1)` 开启，传 `0` 关闭。支持两种内置着色器的 2×～6× 纯光流，模型路径不受影响。短边不足 40 像素时自动使用原光流。

[dev19 快速横移实测](../benchmarks/pan/README.md)覆盖三个后端。内置标准版的全分辨率纯光流在六层金字塔下自动使用带方向检查的宽搜索，适用于 2×、3×、4×。性能版和半分辨率光流默认只做局部搜索。D3D11 用 `--wide-motion`、Python 的 `wide_motion=True` 或 C 的 `fxSetWideMotion(fx, 1)` 显式开启，C 接口传 `0` 可强制关闭。Python 省略该选项或传 `False` 都沿用 DLL 的默认选择。重复纹理与透视变化可能引起误匹配，详见[接入指南](../integration.md#快速横移)。

[v0.6.5 像素画实测](../benchmarks/v0.6/BENCHMARK-v0.6.5.md)针对纯色背景上独立移动的小图案。用 `--multiplier 4 --luma8 --pixel-art` 试用，支持 2×～6×。Python 用 `D3D11(luma8=True, pixel_art=True)` 配合 `interpolate_batch` 或 `interpolate(..., flow_only=True)`。C 接口用 `fxSetPixelArt(fx, 1)` 开启，传 `0` 关闭。仅支持内置着色器的纯光流路径。默认关闭，3D 游戏建议保持关闭。角色落地、突然转向或中途被遮挡时仍可能错位。

[v0.6.4 RGB 回读实测](../benchmarks/v0.6/BENCHMARK-v0.6.4.md)覆盖内存接口和精度切换。只需要 RGB 时可调用 `fxInterpolateRGB`，输入仍为两张 RGBA8，输出缓冲区为连续的 `(倍率 - 1) × 宽 × 高 × 3` 字节。内置着色器在 GPU 上打包，自定义 HLSL 由 CPU 去掉透明通道。Python 纯光流单帧和批量接口使用内置着色器时自动选择新路径。原有 RGBA 与纹理接口保持兼容。

[v0.6.3 GPU 实测](../benchmarks/v0.6/BENCHMARK-v0.6.3.md)覆盖双向搜索和对称时刻合成。内置 3× 在一次合成调度中输出两帧，4× 另用原有中点路径。T600 上 1080p 整批 GPU 中位耗时分别降低 9.38% 和 7.49%。自定义 HLSL 沿用原有调度方式。

[v0.6.2 实测](../benchmarks/v0.6/BENCHMARK-v0.6.2.md)记录启动耗时、批量回读和 Python 转换开销。C/C++ 可向两个创建函数传入 `FX_SHADER_STANDARD` 或 `FX_SHADER_PERFORMANCE`，通过 `fxUsesEmbeddedShaders(fx)` 检查是否使用内置着色器。

CLI 优先读取 EXE 旁的同名 HLSL。Python 标准模式优先读取包内的 `midpoint.hlsl`，性能模式优先读取 DLL 旁的 `midpoint-performance.hlsl`。文件与内置源码逐字节一致时复用预编译结果，有差异时动态编译。显式指定的路径必须存在。自定义着色器在创建时读取一次，首次 3×～6× 按需从同一份源码编译额外入口。修改源码后请重建上下文。

[连续帧验证](../benchmarks/v0.6/BENCHMARK-v0.6-validation.md)覆盖 15 个镜头、3,454 次过渡。3× 和 4× 在两张插帧之间的运动边缘误差较高，尤其要留意 2D 小物体。使用 `python -m frayxel.batch_sequence data/test runs/temporal.csv` 复测。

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

可选的 `--performance` 将精细层每方向的候选从 8 个减至 4 个，保留全分辨率融合。T600 上 1080p AI 总 P95 降低约 9%，赛车回归集 PSNR 下降约 0.052 dB，详见[性能与画质对照](../benchmarks/v0.5/BENCHMARK-v0.5-dev35.md)。默认仍使用完整搜索。该选项可与纯光流或指定模型搭配。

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

C++ 调用接口见 [native/frayxel.h](../../native/frayxel.h)。每个工作线程创建一个上下文，顺序复用，结束时调用 `fxDestroy`。传入紧密排列的 RGBA8 内存和 121 个 float 权重，按 `w[8][12]`、`b[12]`、`out[12]`、`bias[1]` 排列。权重指针为空时使用纯光流合成着色器。使用返回码检查失败，并在同一线程读取 `fxLastError()`。

## 接入 D3D11 纹理

链接 `frayxel_gpu.lib`，包含 `frayxel.h`，运行时提供 DLL，使用模型时另备权重。下面的 `device` 来自宿主，`weights` 指向按上文顺序展开的 121 个 float。JSON 读取示例见 [native/main.cpp](../../native/main.cpp) 中的 `readModel`。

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
- 默认按 SDR 处理，颜色值在 0 到 1 之间。10 位输出建议使用 RGB10A2 和默认浮点亮度。两帧使用相同编码，不接受 sRGB 视图。v0.7.4 起用 `fxCreateD3D11Ex` 显式选择 [scRGB 或 HDR10 PQ](../integration.md#hdr-接入)。
- 设备需能创建延迟上下文。DLL 在延迟上下文记录命令，再由即时上下文执行并恢复管线状态。调用返回 0 代表已提交。可在同一即时上下文继续排队读取结果。跨设备、CPU 读取或外部消费者需要宿主另行同步。分辨率变化时内部资源会重新分配。
- 纹理上下文用于 `fxMidpointD3D11` 和 `fxInterpolateD3D11`。内存输入和训练采样仍用 `fxCreate`。建议在加载阶段创建上下文。
- 运行 `ctest --test-dir build -C Release --output-on-failure` 检查默认编号 0 的显卡。也可用 `.\build\Release\frayxel_texture_test.exe .\build\Release\midpoint.hlsl 1` 指定 DXGI 编号 1。完整的资源创建和逐字节对比见 [tests/texture.cpp](../../tests/texture.cpp)。
