# 实验方法与复现

## 比较对象

在 668cb01 的私有副本中直接包含 native/gpu.cpp，复用正式 Release 内嵌着色器。编译时要求存在分档光流，运行时检查栏杆校正和光流细化已启用。基线保留原始着色器，候选只替换 lineConsensus 和 correctLines。每次都从相同的两帧 RGBA8 输入完整调用 fxInterpolateRGB，无历史状态输入。候选不读取原始中间帧、标注框或倍率。固定的 0.9.1 合成边缘保护未改动。

- 对已经匹配的长线，目标投影靠近或越过边界时，由源帧梯度和匹配置信度补足权重。五个位置的同坐标梯度几乎不变时，压低权重，避免带动静止图案。沿用正式版的 1.5 px 位移分歧条件。
- 缺少长线匹配时，沿两条正交方向分别采样 ±(6, 2) 和 ±(−2, 6) 像素附近的光流。每对按邻点分歧与偏移量独立降权，再合并建议。对接近静止的向量和高周期重复纹理减弱或禁用平滑。复用此前[双采样实验](../rail092/)的周期性限制，向量网格和调度次数保持不变。
- 初筛时，仅从内侧借两点在部分高倍率边缘上退步。对邻域平滑强制加入反向误差筛选则削弱 2× 收益。对所有近边缘亚像素位移进行校正，合成横栏单帧全图误差最多增加约 5.8%。这些分支均已舍弃。压缩包只保留基线对照和锁定方案的记录。

## 取样

复测目的为检查加入分档光流后，以往栏杆实验的触发率与退步是否仍然存在。复用[已登记窗口](../game_library/tested.csv)和[栏杆标注](../rail092/)，没有新增片段。游戏为《极限竞速 地平线 5》《赛博朋克 2077》《只狼》。所有帧号从 0 起算。

| 文件前缀 | 范围与用途 | 每档输出 |
|---|---|---:|
| final-dev | c374417 从 78 开始的 120 个帧间隔，用于初筛 | 250 |
| final-hold | c191705 从 1092 开始、f126878 从 690 开始、s207921 从 882 开始，各 60 个间隔 | 375 |
| final-nine | decode.ps1 中九段各 120 个间隔的固定回归 | 2,250 |
| final-general | geometry091 的 72 个窗口，各取开始处一批 2×、4×、6× | 648 |
| synth / stress | 640×360 的九种合成图案，起始相位 0 用于筛选，另两种平移相位复核 | 81 / 162 |

60 fps 实录每 N 帧取一对输入，连续批次共享端点。评价 N−1 张中间帧。不同倍率有重叠时刻，档位和倍率之间不能累加为独立样本。验证集本轮未用于调参，和以往实验有素材重叠，不能代表新游戏。前四段沿用已有 RGB 缓存，九段由本机 FFmpeg git-2019-10-22-0b8956b 解码。不同解码器可能产生舍入差异。

CSV 每行存放一帧各区域的 RGB 绝对误差之和。full 为整图，edge16 与 edge80 分别为四边向内 16 和 80 px 的并集，box 为预设框，strip 为每段三个时刻的贴栏窄条。窄条按 480×270 标注线性插值后放大到 1080p，边界按像素坐标判定，和早期多边形填充可能相差一像素。pixels 是窄条像素数。fixed 只统计合成棋盘覆盖区。gradient 是框内横纵一阶差分的绝对误差之和。temporal 和 edgeTime 分别计算框内和外圈 80 px 的相邻生成帧差分相对真实差分的绝对误差，跨批次跳过共同端点。无前一输出时记零。这两项无法直接测量主观闪烁。changed 是相对基线变化的像素数。

probe 读回正式版 2×9 匹配纹理中的两轴和有效分区置信度，positive 用九种合成图案的 99 对输入检验读回路径，两个档位均有 88 对超过阈值。devbase 为标准档筛选集关闭校正的对照。time 使用 c191705 缓存，按相同起点交替基线和候选的先后顺序，读取 GPU 时间戳的光流及合成总和，含 RGB 打包，排除上传、读回、游戏渲染和呈现。

## 离线复核

从实验目录执行以下 PowerShell 命令，需 Node.js。前两条汇总命令分别计算标准档和平衡档的 12 段留出结果。

```powershell
$lab = (Get-Location).Path
Expand-Archive results/records.zip -DestinationPath "$env:TEMP/rail-results" -Force
Push-Location "$env:TEMP/rail-results"
node "$lab/verify.mjs"
node "$lab/summary.mjs" n final-nine0.csv final-hold0.csv
node "$lab/summary.mjs" n final-nine2.csv final-hold2.csv
node "$lab/summary.mjs" scene stress0.csv
node "$lab/summary.mjs" n time0.csv
node "$lab/summary.mjs" n time2.csv
Pop-Location
```

## GPU 复跑

使用 Windows、MSVC、CMake、Windows SDK 的 fxc 和 Node.js。仓库根目录中用默认开关构建 frayxel_gpu Release，以下假定生成目录为 build/release。若 fxc 不在 PATH，向 run.ps1 传入 -Fxc 的完整路径。Adapter 按本机 DXGI 枚举选择。本次为 1。

```powershell
cmake -S . -B build/release -A x64
cmake --build build/release --target frayxel_gpu --config Release
./experiments/rail_edges092/run.ps1 -Bundle build/release/Release -Out ../.test-tmp/rail-replay -Adapter 1 -SyntheticOnly
```

移除 -SyntheticOnly 后还需要原有 runs/showcase_dev5 下的 h264、build/rail-trigger092 的四个 NPY 缓存和 build/geometry091/frames 的 72 个 NPY 缓存，另需 FFmpeg。脚本核对九段原片的散列和窗口后在独立输出目录解码。若更换解码器，请使用空输出目录。完整复跑会生成 compare.html，含九段中每倍率按窄条相对误差变化选取的首、中、尾和三个合成示例。只在本机查看，勿将录像、裁切和比较页提交仓库。
