# v0.7.2 · 遮挡边缘取色

D3D11、D3D12 和 Vulkan 的标准版采用 [guard 方案](../../../experiments/visibility/README.md)。在 156 组游戏实录中，多余轮廓减少 3.22%，遗漏轮廓增加 0.40%。整体变化较小，局部仍有细节损失。相比修正更强的 fit，选择 guard 的主要原因是遗漏轮廓较少，双卡固定准星复查也更稳定。

[合成着色器](../../../frayxel/midpoint.hlsl)沿用两条轨迹的颜色和位置误差。提供替换颜色的轨迹偏离目标超过 1 像素时，逐渐减弱替换力度。两帧同位置颜色或较好轨迹的两端颜色相差不超过约 4/255 时，保留原有力度。无需新增采样、调度、纹理或配置。沿用 V1，支持 2×、3×、4×。

## 游戏实录

[D3D11 标准版复测](results/full-1-sdk.csv)使用 T600 Laptop GPU，7 段录像，312 张中间帧。各倍率含 32 组 1080p 和 20 组 1440p，部分时间窗重叠，含同源缩放。以下是相对 v0.7.1 的误差总量变化，负值表示改善。PSNR 按全部 RGB 样本汇总，从 25.100 dB 升至 25.111 dB。

| 倍率 | RGB 平方误差 | 多余轮廓 | 遗漏轮廓 | 运动边缘时序误差 | 平方误差下降 / 上升 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2× | −0.327% | −2.395% | +0.290% | −0.052% | 49 / 3 |
| 3× | −0.215% | −2.670% | +0.324% | −0.059% | 43 / 9 |
| 4× | −0.252% | −3.610% | +0.475% | −0.085% | 42 / 10 |
| 合计 | −0.247% | −3.220% | +0.404% | −0.072% | 134 / 22 |

轮廓使用 Canny 60/140 和 5×5 匹配窗口。输出边缘在参考图中没有对应点算多余，反向统计遗漏。时序误差包含原帧衔接，按运动边缘相邻画面的有符号 RGB 误差变化计算。119 组多余轮廓减少，125 组遗漏增加。轮廓计数不能直接换算为主观重影或流畅度。

### 局部和 HUD

- [3× 快速转镜](results/edges-1-sdk.csv)的合成前景轮廓内侧、外侧平均绝对误差分别增加 0.284%、0.043%。《战神》第 68 至 71 帧的头部、手部、肩部窗口分别变化 +0.107%、+0.076%、−0.379%，窗口中包含背景。
- [4× 模拟手指](results/detail-1-sdk.csv)的手指区域误差下降 0.274%，指间空隙上升 0.164%。这两项局部复测和完整实录的逐行指标与独立 guard 实验一致。此前[单侧可见背景](../../../experiments/visibility/results/layers-1-guard.csv)也有约 0.1% 的误差增加。
- [录像叠加](results/hud-1-sdk.csv)使用同一批 156 组素材。绿色准星与不透明文字笔画分别检查 6,240 和 263,640 个像素，输出均与原版一致。任一 RGB 通道误差超过 32/255 的字幕像素比例从 16.091% 降至 16.077%，字外邻域从 4.525% 升至 4.585%。邻域也包含运动背景。
- [原生 HUD](results/native.csv)覆盖双卡、三后端、三个倍率、1080p 双向 96 像素平移。准星、血条、移动细线和栏杆超阈值计数不变。合成字幕每个后端在 T600 上由 28,440 增至 28,480，AMD 核显由 28,434 增至 28,482。该表的分进程计时受频率影响较大，下面采用同进程交替测量。

## 三后端核对

[原生 RGBA8 纹理](results/paired.csv)取 Spider-Man 第 36 帧、《战神》第 64 和 68 帧作为各组起点，覆盖 1080p、1440p、2× 至 4×，每卡每后端 18 组。此处专门选取移动镜头，样本少于完整回归。

| 显卡 | 后端 | RGB 平方误差 | 多余轮廓 | 遗漏轮廓 | 时序误差 |
| --- | --- | ---: | ---: | ---: | ---: |
| T600 | D3D11 | −0.346% | −3.717% | +1.201% | −0.153% |
| T600 | D3D12、Vulkan | −0.346% | −3.712% | +1.199% | −0.153% |
| Radeon Graphics | 三后端 | −0.338% | −3.803% | +1.134% | −0.147% |

同一卡上，v0.7.2 的 D3D12、Vulkan 输出相对 D3D11 的平均通道绝对差在 T600 上分别为 0.000144、0.000240，在 Radeon 上均约为 0.000001（8 位通道数值）。不同后端的像素可能有差异。

## GPU 时间

表内为同场景新旧版本 GPU 时间分位数变化率的中位数。正值表示耗时增加。比较每对输入的光流和合成，不含采集、读回、排队和呈现。测试未锁定频率，微小负值不足以说明加速。

| 后端 | T600 P50 | T600 P95 | Radeon P50 | Radeon P95 |
| --- | ---: | ---: | ---: | ---: |
| D3D11 | +0.31% | +0.28% | −0.04% | +0.30% |
| D3D12 | +0.58% | +0.44% | −0.38% | −0.16% |
| Vulkan | +0.12% | −0.02% | −1.11% | −1.19% |

[D3D11 T600](results/timing-1-base-sdk.csv) 和 [Radeon](results/timing-0-base-sdk.csv) 各用三组 1080p、两组 1440p 游戏输入，预热 8 轮，交替采集 24 轮。按分辨率和倍率汇总为六组。T600 1080p 的 2×、3×、4× P50 依次为 2.085 → 2.099、2.655 → 2.668、3.428 → 3.434 ms。2× 两版 P95 均明显高于 P50，分别为 4.636 和 4.670 ms。

[D3D12 和 Vulkan](results/paired.csv) 使用上述 18 组原生输入。每组同设备、同队列，在 8 次预热后按新版、旧版、旧版、新版循环，每版采集 20 次。Vulkan 测试程序增加了与 D3D12 相同的双 DLL 计时方式，仅用于本地评测。

T600 D3D12 首轮各组 P50 变化在 −11.77% 至 +14.34% 之间。对两卡中 P50 或 P95 变化绝对值超过 3% 的 7 组做了[独立复测](results/repeat-d3d12.csv)，每组重启测试程序 5 次，每版累计 100 次，保留上表首轮数据。Spider-Man 1080p 3× 和《战神》第 68 帧 1080p 4× 首轮分别增加 14.34% 和 14.01%，复测分别增加 0.39% 和 0.60%。7 组复测 P50 增幅为 0.16% 至 0.75%，P95 变化为 −1.32% 至 +1.99%。未复现持续的大幅回退。

## 兼容与复测

v0.7.1 对照构建的三个 DLL 均与旧开发包逐字节一致。同工具链比较 46 份 D3D11、18 份 DXIL 和 18 份 SPIR-V 字节码，只有 5、3、3 份标准全分辨率纯光流合成变体改变。性能档、半分辨率和模型着色器保持一致。12 项 CTest 均通过。完整包与三个独立包均校验了文件清单和 SHA256，公开头文件与 v0.7.1 一致。三个独立包的动态加载示例和完整包的三个直接链接示例均编译运行成功，各生成 7 张中间帧。未测宿主呈现节奏、实际游戏延迟或 HDR。

Python 测试发现 209 项，通过 194 项，跳过 15 项需要其他实验构建或可选依赖的检查。双卡均通过快速横移、固定 HUD 和独立 guard 对照。另修复两项历史实验检查。分块回退实验改用 HUD 保护后的颜色差，和 CPU 特征保持一致。dev14 测试按完整宏名检查，避免将 `FX_GUARDED_PAN` 误识别为未替换的 `FX_GUARD`。这些调整不进入 SDK。

汇总已保存的 CSV 可运行 `python -m experiments.visibility.report docs/benchmarks/occlusion/results`。重新采集需要本地录像及两版启用 `FRAYXEL_NATIVE_SDR` 和 `FRAYXEL_AUTO_PAN` 的 Release 构建。本机适配器 1 为 T600，0 为 Radeon。下面的 `$old`、`$new` 为两版构建目录，`$work` 为独立测试目录，`$clips` 为录像根目录。

~~~powershell
Copy-Item "$old\Release\frayxel_gpu.dll" "$work\base.dll"
Copy-Item "$old\Release\midpoint.hlsl" "$work\base.hlsl"
Copy-Item "$new\Release\frayxel_gpu.dll" "$work\sdk.dll"
Copy-Item "$new\Release\midpoint.hlsl" "$work\sdk.hlsl"
python -m experiments.occlusion.evaluate $work $clips --names sdk --all
python -m experiments.visibility.edges $work $clips --names sdk
python -m experiments.occlusion.detail $work --names sdk
python -m experiments.hud.native $old $new "$work\native.csv"
python -m experiments.visibility.native $old $new $clips "$work\paired.csv"
foreach ($i in 1,0) {
    python -m experiments.flow17.evaluate $work --adapter $i --rounds 24 --names base sdk --clips $clips
}
~~~

复测 D3D12 时，按 CSV 的起始帧和倍率准备相同的两帧 RGBA8 数据，用 `sdr_d3d12.exe` 的 `--bench` 后接旧 DLL 的绝对路径。每轮交替反转 7 组的执行顺序，按原生测试的顺序拆分 40 次时间戳。录像字幕使用 `experiments.hud.game.overlay`，对 `flow17.evaluate.clips` 和 `flow18.evaluate.additional` 的全部输入分别执行两版。
