# 最细层采样中心复测

ea8e3e5（v0.8.4），Windows D3D11 标准档 SDR。设备 1 为 T600 Laptop，0 为 Radeon Graphics 1002-1638。只在[外部探针](build.py)替换最细层搜索，保持网格坐标、父层运动提议、惩罚、合成和 HUD 路径。每批原位输入核对直接父层向量与基准逐字节一致。没有改动正式 SDK。

## 方案

- [采样中心](center.hlsl)分别读取正反方向源图的中心亮度和距中心 1.5 像素的上下左右亮度。对每个轴比较两侧与中心的亮度差，差距大于 0.025 后逐渐向更接近中心的一侧偏移。单次搜索内所有候选共用偏移，包括静止。away 每轴上限 1 像素，half 为 0.5 像素，toward 反向，steep 仅在一侧平缓时明显偏移，axis 只取偏移权重更大的轴。fixed 始终向右移 1 像素作对照。same 重新编译原始搜索，首轮全部输出与内嵌版一致。
- [补采](support.hlsl)的 blend 在偏移非零时按 60% 原位、40% away 的权重组合匹配代价，仍只选一个向量。cross 与 corners 在原九点外补间距 1.5 像素的四个轴向点或角点，代价乘 9/13。所有方案没有增加运动候选或调度。
- T600 先对每段录像序号 0 的 2× 和 4× 各 10 个窗口筛选。half 的两组全帧平方误差分别降 0.029%、0.010%，但平移敏感性都上升。blend 的两组平移差异数下降，选两者扩大复测。cross 和 corners 的 4× 大幅变化像素数分别增加 1.87%、1.51%。首个补采任务中断，原始部分记录保留在 support，统计使用完整重跑的 support2。

## 样本与指标

沿用[网格平移](../grid_shift/TEST.md)与[运动边界插值](../edge_interp/TEST.md)已登记的相同窗口。grid 含 8 款游戏、10 段实录。去掉切镜后，2× 58 批、4× 28 批，切镜回退另核对一致。运动组分别有 40、20 批。held 去掉参与筛选的运动窗口，保留相同片源的 30、10 批。hd 另有四段 1080p 人物动作实录，2×、4× 各 36 批。每卡每种方法共 286 张有参考帧的输出。组间存在重叠。双卡 grid 和 hd 的基准行与上一轮相同。

[分组结果](results/summary.csv)按组内总量计算相对变化，负数为降低。sse、l1 为全图 RGB 平方和绝对误差，edge 为运动边缘绝对误差，temporal 为时序误差。extra、missing 为多余与遗漏轮廓数量。bad 为最大通道误差大于 32 的像素数，fix 为从大于 32 降到不超过 16，harm 相反。diff8、diff32 统计两输入共同右移 1 像素、输出复位后差异超过 8、32 的内部像素数，edge8 限于运动边缘。joint_wins 要求 edge、temporal 和 missing 同时下降。worst_frame 为最差批的中心编号，hd 为起始编号。

## 结果

| 全帧平方误差变化，T600 / Radeon | 半像素偏移 | 双中心补采 |
|---|---:|---:|
| 运动 2× | −0.018% / −0.017% | +0.010% / +0.012% |
| 运动 4× | −0.009% / −0.013% | +0.002% / −0.007% |
| 人物 2× | −0.087% / −0.090% | −0.073% / −0.072% |
| 人物 4× | −0.033% / −0.040% | −0.034% / −0.032% |

- 运动 2×，half 在 T600 修复 12,354 个大错像素，同时新增 12,257 个。核显为 12,323 和 12,220。两卡的 diff8 分别上升 0.161%、0.210%。blend 在两卡都降低 diff8 约 0.24%，但在未参与筛选的 4× 运动窗口，两卡各只有 3/10 批平方误差下降。
- 人物 2×，两种方法都降低了部分误差，但两卡遗漏轮廓增加约 0.22%～0.46%。见[分录像记录](results/clips.csv)。低误差画面的相对退步需结合绝对值看。林地中心 2 的 2× 半像素方案在 T600 平方误差从 233,370 增至 240,939（+3.24%），两者大错像素都为零。
- [真实相邻输入](results/adjacent.csv)只测 T600 2×。120 对中排除两对切镜。80 对运动组的平移变化占比从 2.51951% 变为 half 2.53119%、blend 2.50710%。相对原位基准，内部网格任一分量改变的比例分别为 2.48%、1.59%，输出像素变化超过 8 色阶的比例分别为 0.31%、0.21%。无真实半帧，不能用这些数据直接判断画质。
- [截图](sheet.ps1)依据测试后挑选的局部正反例，展示 64×40 区域，最近邻放大 5 倍。无畏契约和 WWE 局部误差虽降低，大片错位仍在。绝地求生第 1132 帧的图标在半像素方案下出现缺口。图中数值只针对画面所示区域。

## GPU 耗时

复用上一轮四对固定 1080p 画面，各方法预热 8 次，轮换执行 24 次，核对重复输出。统计光流和合成总耗时，各场景分别与基准比较再取四组变化率的中位数。小于 1% 的波动不视作稳定加速。[各组 P50、P95](results/timing.csv)

| 方法 | T600 P50 / P95 | Radeon P50 / P95 |
|---|---:|---:|
| half 2× | +0.91% / +0.91% | −0.35% / −2.53% |
| half 4× | +0.67% / +0.66% | +0.18% / +0.60% |
| blend 2× | +12.59% / +12.58% | +7.45% / +5.10% |
| blend 4× | +8.48% / +8.44% | +6.36% / +3.40% |

两者都暂不合入。不能据此排除上层匹配、遮挡或运动候选缺失的影响。未验证其他档位、后端、任意时刻、HDR 和实时宿主。

## 复现

原始数据留在仓库外 .test-tmp/frayxel-center084。复用上一轮的素材和 frayxel-scenes084、frayxel-grid084 外部记录。从仓库根目录使用新路径执行。

~~~powershell
$t = (Resolve-Path ../.test-tmp).Path
$py = Join-Path $t 'frayxel-dev/python/python.exe'
$env:PYTHONPATH = "$t/frayxel-wall084;$((Get-Location).Path)"
$p = Join-Path $t frayxel-center084-replay
& $py -m experiments.grid_center.build $p "$t/frayxel-check084/sdk/Release"
& $py -m experiments.grid_center.probe $p screen 1 screen same away half toward steep axis fixed
& $py -m experiments.grid_center.probe $p screen 1 support2 blend cross corners
& $py -m experiments.grid_center.probe $p grid 1 grid1 half blend
& $py -m experiments.grid_center.probe $p hd 1 hd1 half blend
& $py -m experiments.grid_center.probe $p grid 0 grid0 half
& $py -m experiments.grid_center.probe $p hd 0 hd0 half
& $py -m experiments.grid_center.probe $p grid 0 mix0 blend
& $py -m experiments.grid_center.probe $p hd 0 mixhd0 blend
& $py -m experiments.grid_center.adjacent $p
& $py -m experiments.grid_center.probe $p time half blend
& $py -m experiments.grid_center.report $p "$p/results"
& $py -m experiments.grid_center.gallery $p
& ./experiments/grid_center/sheet.ps1 $p
~~~
