# v0.7.0-dev19 · 三后端快速横移优化

[完整 SDK](https://github.com/shiquc/Frayxel-Frame-Generation/blob/91ec797f04bb5a6ba70c2068feae73624a7a5896/packages/Frayxel-SDK-0.7.0-dev19-win64.zip) · [接入与回退](../../integration.md#快速横移) · [评测数据](results/) · [复测工具](../../../experiments/flow19/)

**正常构建的 D3D11、D3D12 和 Vulkan DLL 已包含优化。** 内置标准版在全分辨率纯光流达到六层金字塔时自动启用，适用于常见的 720p、1080p 和 1440p 输入及 2×～4× 生成。V1 函数表和结构体不变。性能版与半分辨率光流默认沿用局部搜索。模型路径不变。

## 实现和取舍

[共享着色器](../../../frayxel/midpoint.hlsl)保留 [dev17](../fast-search/README.md) 的误差门槛 0.35、远距离惩罚 0.05 和至少 20% 的匹配代价优势。再用 [dev18](../direction-vote/README.md) 的方向统计过滤离群结果。每个 4×4 粗网格组最多 32 票，反向向量先翻转符号。远位移至少要有 5 票同向支持，且超过反方向。平票时两个方向均恢复局部解，避免左右偏置。新增开销为组内计数和两次同步，不新增调度或回读。

[20 批 3× 实录](results/clips-3x-1-base-vote-combo.csv)中，dev18 与叠加 dev16 边缘网格修正的方案，累计平方误差均为 83,902,157,338，运动边缘时序误差均下降 1.594%。因此不引入 dev16 的额外相机拟合，dev15 也继续作为实验对照。

## D3D11 实录验证

在 T600 Laptop 上用两版内置标准着色器，对比 dev13 默认配置和 dev19 默认配置。两版均未显式设置宽搜索。沿用 dev18 的七段本地录制、取样区间和指标。输入为相隔 2、3 或 4 帧的两张真实画面，期间的原帧用作真值。按每批生成帧的 RGB 平方误差总和判断改善。ΔPSNR 由累计平方误差计算，时序误差在运动边缘比较相邻帧的残差变化。不同倍率与尺寸可能共用起点。

| 输入 | 倍率 | 改善 / 持平 / 退步 | ΔPSNR (dB) | 时序误差变化 |
| --- | --- | ---: | ---: | ---: |
| 1080p | 2× | 1 / 31 / 0 | +0.006 | −0.06% |
| 1080p | 3× | 5 / 26 / 1 | +0.145 | −0.37% |
| 1080p | 4× | 8 / 23 / 1 | +0.711 | −2.81% |
| 1440p | 2× | 6 / 13 / 1 | +0.257 | −0.57% |
| 1440p | 3× | 8 / 12 / 0 | +0.959 | −1.74% |
| 1440p | 4× | 8 / 12 / 0 | +0.923 | −2.39% |
| 合计 | | **36 / 117 / 3** | **+0.731** | **−1.79%** |

[原 60 批](results/original-1.csv)改善 23 批，退步 3 批。God of War 第 68 帧起点 1080p 3× 下降 0.036 dB，Spider-Man 第 200 帧起点 1080p 4× 和 1440p 2× 分别下降 0.009 和 0.017 dB。[新增 96 批](results/additional-1.csv)的 13 批改善全部来自 Spider-Man，1440p 4× 的多余轮廓仍增加 2.16%。全组没有误触发硬切或相邻输出完全重复。局部停顿、手部形变和宿主呈现节奏仍需实机观察。

## GPU 时间

D3D11 运行版每对输入的光流加合成时间，单位 ms。两版交替执行，每个窗口预热 8 轮后各测 24 轮。1080p 用三个窗口，1440p 用其中两个。表内为中位数，P95 可由 [T600](results/timing-1.csv) 和 [Radeon 核显](results/timing-0.csv) 原始数据复核。

| 输入 | 倍率 | T600 dev13 → dev19 | Radeon dev13 → dev19 |
| --- | --- | ---: | ---: |
| 1080p | 2× | 2.050 → 2.063 | 4.515 → 4.585 |
| 1080p | 3× | 2.602 → 2.619 | 5.568 → 5.598 |
| 1080p | 4× | 3.500 → 3.353 | 7.662 → 7.005 |
| 1440p | 2× | 3.667 → 3.638 | 8.022 → 8.050 |
| 1440p | 3× | 5.032 → 4.762 | 11.329 → 10.061 |
| 1440p | 4× | 6.922 → 6.347 | 17.175 → 14.580 |

### D3D12 与 Vulkan

两张卡分别测 Spider-Man 第 36 帧和 God of War 第 64 帧起点。每个后端每张卡 12 组，覆盖两种分辨率和三个倍率。各有 9 组平方误差下降、3 组持平。共 48 组，窗口与 D3D11 测试有重合。

[独立进程](results/native.csv)各预热 8 批，取后 40 批 GPU 时间。T600 的 D3D12 单组中位数变化从 −32.11% 到 +43.86%，波动明显。用[同进程复测](results/paired-d3d12.csv)加载两版 DLL，在同一设备和队列上按新版、旧版、旧版、新版的顺序循环执行，预热 8 批后两版各保留 20 批。以下为各组中位耗时相对变化的中位数和范围，负值代表耗时减少。

| 后端 | 显卡 | 中位变化 | 最小至最大 |
| --- | --- | ---: | ---: |
| D3D12 同进程 | T600 | −1.46% | −5.02% 至 +0.80% |
| D3D12 同进程 | Radeon | −2.12% | −17.31% 至 +2.31% |
| Vulkan 独立进程 | T600 | −1.81% | −8.74% 至 +0.81% |
| Vulkan 独立进程 | Radeon | −4.29% | −20.46% 至 +1.04% |

计时未包含宿主的采集、排队和呈现。不同镜头的收益会变化，不能直接换算为游戏帧率。

## 验证与复测

- 默认构建和 `-DFRAYXEL_AUTO_PAN=OFF` 构建各通过 12 项原生测试。关闭时，46 个 D3D11 原有着色器和 34 个原有 DXIL、SPIR-V 文件均与本机 dev13 编译结果一致。
- 两张卡的三后端标准档，在指定 1080p 合成纹理上左右横移 336 像素。2×、3×、4× 生成帧的中心模板位置误差均不超过 1 像素。该检查只反映中心模板，无法代表全图命中率。
- 三个 SDK 组件分别安装，动态加载、导入库链接和缺 DLL 时直通的示例均通过。

在项目根目录运行。仅汇总已有 CSV 需要 NumPy。重新生成画质数据还需 OpenCV、本地原片和两套 Release 构建。基线为 dev13，可用提交 `d003e77` 构建。两套构建都启用 `FRAYXEL_NATIVE_SDR` 和 `BUILD_TESTING`，额外构建 `frayxel_flow_probe` 用于光流读回。适配器序号按实际设备调整。

```powershell
python -m experiments.flow18.report docs/benchmarks/pan/results/original-1.csv
python -m experiments.flow18.report docs/benchmarks/pan/results/additional-1.csv
python -m experiments.flow18.report docs/benchmarks/pan/results/timing-1.csv --timing

$clips = '..\.test-tmp'
$base = "$clips/frayxel-dev13/build"
$build = "$clips/frayxel-dev19/build"
$out = "$clips/frayxel-dev19/repro"
ctest --test-dir $build -C Release --output-on-failure
$env:FRAYXEL_FLOW19 = (Resolve-Path "$build/Release").Path
foreach ($i in 1,0) {
    $env:FRAYXEL_TEST_ADAPTER = $i
    python -m unittest tests.test_flow19
    python -m experiments.flow19.compare $base $build $clips $out --adapter $i --rounds 24
}
python -m experiments.flow19.compare $base $build $clips $out --adapter 1
python -m experiments.flow19.native $base $build $clips $out
python -m experiments.flow19.native $base $build $clips $out --paired
```
