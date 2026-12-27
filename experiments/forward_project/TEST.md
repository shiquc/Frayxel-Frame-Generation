# 正向运动投影 A/B

ea8e3e5（v0.8.4）。Windows D3D11，标准档 SDR，RGBA 批处理 2×、4×。NVIDIA T600 Laptop 为设备 1，AMD Radeon Graphics 1002-1638 为设备 0。实验仅在外部 DLL 中启用。没有改动正式 SDK，未覆盖其他档位、后端、HDR、自定义时刻或实际游戏内呈现。

## 设计

[上一轮](../level_trace/)发现，向最细层写入准确的细条运动后，合成结果仍可能漏掉整条前景。本轮保留正式搜索和反查，再将端点网格运动送到目标位置。

- [外部构建](build.py)每批清空一张 R32_UINT 纹理，追加一次 [GPU 投影](project.hlsl)。每 4×4 源格两方向各取一条轨迹，位移 6 至 1000 像素，剔除越界和往返误差超过 min(4, 1.5 + 0.04 × 速度) 的轨迹。对每个插帧时刻写到对应目标格，跳过两方向均与该轨迹接近的格。按速度、往返误差和距格心的距离打分，原子取最大值。每格每时刻仅保留一条整数位移，两个分量各占 11 位，分数占 10 位。1080p 为三个时刻预留约 1.48 MiB，2× 也使用这个布局。
- 合成时检查两条原有轨迹与新候选的距离、投影端点颜色差、固定位置颜色变化和边界。保留已有 HUD 分支，原有两侧都已回到输入平均色时跳过，最后仍执行固定边缘保护。投影不保证能识别所有 HUD 或遮挡。
- front 优先比原有两条轨迹都快且端点颜色一致的运动。match 要求原有轨迹有落点偏差，且候选颜色残差比原两侧中较小者低至少 0.015。both 取 match 与 0.65 倍 front 权重的较大者，只在 T600 主组筛选。[cross](cross.hlsl) 在 front 上要求前景两个端点在另一个时刻的背景速度相互吻合，且前景快至少 6 像素，再核对中心颜色。只按通用信号判断。

## 实录对照

复用[网格平移](../grid_shift/)和[采样中心](../grid_center/)已登记的同一批回归窗口。grid 为 8 款游戏 10 段实录，90 批剔除 4 个切镜后，2× 有 58 批、4× 有 28 批。hd 另有四段 1080p 动作实录，2× 和 4× 各 36 批。每卡每个完整方案共计 286 张带真实参考的插帧。比较所有输出时刻。每批核对原位最细层向量与基准一致，切镜输出不变，基准统计与上轮逐行相同。双卡 grid 额外做了只运行投影、禁用替换的[对照](control.py)，共 300 张图与基准逐字节一致。

[分组数据](results/summary.csv)和[逐片数据](results/clips.csv)中的 sse、l1、edge、temporal 为全图 RGB 平方误差、绝对误差、运动边缘绝对误差和时序误差的相对变化。extra、missing、bad 为多余轮廓、缺失轮廓、最大通道误差超过 32 的像素数变化。diff8、diff32、edge8 为两输入同时右移一个像素后复位的差异数变化。均按组内合计计算百分比，负值为减少。fix 为最大通道误差从超过 32 降到不超过 16 的像素数，harm 为反向，changed 为相对正式版改变的像素数。2×、4× 取样有重叠。下表为 match 的平方误差变化。

| 显卡 | 主组 2× | 主组 4× | 动作 2× | 动作 4× | 动作 4× 去掉片段 7 |
| --- | ---: | ---: | ---: | ---: | ---: |
| T600 | +0.00429% | +0.00161% | -0.01025% | -0.06517% | -0.00333% |
| Radeon | +0.00267% | +0.00198% | -0.01069% | -0.06361% | -0.00304% |

- T600 主组 2× 的 front 修复 352 个大误差像素，新增 1331 个。4× 修复 519 个，新增 1784 个。both 仍有较多新增大误差。cross 限制较严，2× 修复 7 个、新增 22 个，4× 修复 13 个、新增 12 个。
- match 在动作组 4× 有一定收益，T600 修复 1373 个大误差像素，其中 1273 个来自片段 7。去掉这一段，两卡的平方误差降幅均接近 0.003%。不宜按单片效果推断总体收益。
- [局部对照](gallery.py)按 48×32 窗口的最大通道绝对误差均值变化选取正反例，取 160×96 原图区域，最近邻放大 2 倍。从左到右为真实帧、正式版、实验版。片段 7 起始 200 的 4× 中点，front 补回亮色横线的一部分，仍有断块。p171636 中心 258 的 2× 中点，front 在深色前景上引入了背景亮斑。极值裁图不代表平均表现。

## 已知运动复核

[合成测试](known.py)复用上轮 3 个种子和两种速度。inject=0 使用完整正式搜索，inject=1 仅在最细层从未试过合适候选的前景格补入已知位移，基准和实验版使用完全相同的光流。[结果](results/known.csv)各自相对同条件基准计算。

16 像素宽细条的 5280 个方向端点在正式光流下全部失配，四种方案在细条应出现的区域都没有改变像素。补入正确运动后，front 和 cross 使细条区域平方误差降低 99.12%，both 降低 86.72%，match 没有改善。背景本身也能匹配时，单靠颜色残差优势无法恢复这类物体。数字仅适用于已知运动的合成区域。

## 性能

四对固定 1080p 实录输入，双卡分别轮换执行各方法，预热 8 次、采集 24 次并核对重复输出一致。[计时](results/timing.csv)为 GPU 光流加合成，包含纹理清空、正向投影及合成复核，排除上传下载、首次分配和编译。[汇总](results/speed.csv)先算单场景中位数，再分别取四个场景的耗时、差值和相对变化中位数。三列独立统计。

| 显卡 | 倍率 | 正式版 | front 增幅 | match 增幅 | cross 增幅 |
| --- | --- | ---: | ---: | ---: | ---: |
| T600 | 2× | 1.827 ms | 3.28% | 3.39% | 6.83% |
| T600 | 4× | 2.784 ms | 5.61% | 5.62% | 7.00% |
| Radeon | 2× | 4.298 ms | 1.58% | 3.53% | 4.36% |
| Radeon | 4× | 6.316 ms | 7.65% | 9.71% | 10.02% |

暂缓合入。先验证在不借助参考帧的情况下，粗层能否持续给出可靠的前景位移。后续如再用正向投影，应核对候选落点覆盖、前后遮挡关系和格间连续性。

## 复现

仓库根目录使用已有 Python 环境。$p 为外部测试目录下新目录，$sdk 为匹配的 Release 目录。原始数据、裁图和构建文件保存在外部 frayxel-project084，复核基准用同级已有的 frayxel-center084。

~~~powershell
& $py -m experiments.forward_project.build $p $sdk
& $py -m experiments.forward_project.run $p smoke
& $py -m experiments.forward_project.run $p grid 1 grid1 front match both
& $py -m experiments.forward_project.run $p grid 1 cross1 cross
& $py -m experiments.forward_project.run $p grid 0 grid0 front match cross
& $py -m experiments.forward_project.run $p hd 1 hd1 front match cross
& $py -m experiments.forward_project.run $p hd 0 hd0 front match cross
& $py -m experiments.forward_project.run $p time front match cross
& $py -m experiments.forward_project.known $p
& $py -m experiments.forward_project.known $p extra
& $py -m experiments.forward_project.control $p
& $py -m experiments.forward_project.gallery $p
& $py -m experiments.forward_project.gallery $p hd
& $py -m experiments.forward_project.report $p "$p/results"
~~~
