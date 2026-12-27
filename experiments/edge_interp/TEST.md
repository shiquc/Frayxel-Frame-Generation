# 运动边界插值复测

Windows x64，ea8e3e5（v0.8.4），D3D11 标准档 SDR，T600 Laptop（1）和 Radeon Graphics 1002-1638（0）。只在外部 DLL 换掉 RGBA 输出的中点和成对合成着色器。每批核对原位输入的最细层双向光流与原版逐字节一致。实验不改变搜索、修复规则、HUD 规则或插帧时刻。未测试其他后端、档位、HDR、单独请求任意时刻或游戏内呈现。

## 设计

[上一轮诊断](../grid_shift/)发现网格起点影响合成结果。在原始运动场上，合成器从目标像素反推来源时先得到 start，再修正到 next。在这两个位置之一或两处（both）尝试[重新插值](edge.hlsl)，最终的落点复核仍沿用原处理。

- joint 按源图颜色相似程度和空间距离重加权四个网格中心的向量。最近格与双线性解差异太小时保留原值。
- verify 在两条运动都不越界时，比较双线性解和最近格在另一端的颜色匹配，最近格明显更好才向其偏移。
- agree 将目标位置的反向预测取反作为参考。最近格比双线性解更接近参考且自身偏差小于 3 像素时，逐渐增加最近格权重。该参考也可能来自错误物体。
- [附加对照](probe.py)中 wide 把 agree 的偏差上限放宽至 7.5 像素。reuse 仅在第二次迭代判断能否复用首次向量。

## 数据与指标

复用已登记的固定窗口，未新增录像。按真实中间帧评估全图，双向对照原片 Canny 60/140 轮廓，容差两像素。edge 为运动边缘 RGB 绝对误差，temporal 沿用历史实验的相邻时刻有符号残差变化，含首尾。extra、missing 为多余和遗漏轮廓。bad 为最大通道误差超过 32 的像素数。fix 从超过 32 降到不超过 16，harm 反向计数。joint_wins 表示 edge、temporal、missing 同时下降的窗口数。按组累加后计算相对变化率，负数表示下降。各组有重叠。

平移对照均为两张输入一起右移 1 像素，输出移回，四边各去掉 160 像素。diff8、diff32 为两输出最大 RGB 通道差超过 8、32 的像素数量，edge8 限定为运动边缘。[主表](results/summary.csv)列出这些计数相对原版的变化率。下文箭头给出实际像素占比。变化少不能代替对真实帧的评分。

1. screen 从[网格平移样本](../grid_shift/results/samples.csv)每片取序号 0，T600 各 10 个 2× 和 4× 窗口筛 8 种组合。joint_both 在 2× 使 diff8 增 0.199%，verify_next 使 diff32 增 1.394%。agree_both 的两项分别降 0.153%、0.315%，进入复核。
2. grid 重测 8 款游戏 10 段录像。2× 60 批、4× 30 批，分别剔除 2 批切镜，切镜结果与原版相同。motion 为 40、20 个运动窗口，held 去掉筛选时用过的窗口，剩 30、10 个，仍为相同片源。另有 18、8 个低位移对照。T600 增测 reuse，两卡均增测 wide。筛选和扩测的重合行逐项核对，基准平方误差及平移差异计数与上一轮一致。
3. hd 另取[四段 1080p 人物运动录像](../motion_regions/README.md)，每段 9 个起点，每倍率 36 批。两卡每卡共计 286 张有真实参考的输出，不重复计入筛选组。逐片对照见[明细](results/clips.csv)。grid 的 center 表示中心帧，hd 的 center 表示起始帧。worst_frame 使用相同编号，表示整批总平方误差增幅最大的窗口。

## agree_both 结果

| T600 | 全帧平方误差 | 运动边缘误差 | 时序误差 | 多余轮廓 | 遗漏轮廓 | 平移变化像素占比 |
|---|---:|---:|---:|---:|---:|---:|
| 运动 2× | −0.068% | −0.020% | −0.013% | +0.094% | −0.161% | 5.4746% → 5.4695% |
| 运动 4× | −0.032% | −0.019% | −0.002% | +0.030% | −0.060% | 10.0643% → 10.0566% |
| 人物 2× | −0.006% | −0.008% | −0.007% | −0.008% | +0.273% | 0.9744% → 0.9790% |
| 人物 4× | +0.033% | −0.009% | −0.005% | +0.212% | −0.222% | 1.8552% → 1.8610% |

运动组 2× 两卡都是 33/40 批平方误差下降，去掉筛选窗口后均为 26/30。T600 修复 3125 个大错，新增 1167 个。人物组 4× 两卡均有 25/36 批下降，但合计误差上升约 0.033%。T600 的 WWE 片段全组上升 0.096%，起点 272 的窗口上升 0.322%。放宽门槛在原 10 段 2× 中使多余轮廓增幅扩大，复用首次向量的全图变化很小。

[T600 实际相邻输入](results/adjacent.csv)共 120 对，去掉 2 对切镜。80 对运动画面的 diff8 比例从 2.51951% 到 2.51862%，38 对对照从 0.89472% 到 0.89580%。change_pct 为两版本原位输出相差超过 8 的占比，运动组为 0.04208%。没有真实半帧。T600 另将原版合成代码通过同一插桩路径重新编译，10 对两种倍率共 40 张输出与内嵌版逐字节相同。

## 计时和图像

[1080p 计时](results/timing.csv)复用四个固定帧对，每组每种方法预热 8 次，轮换执行 24 次，检查重复输出。统计 GPU 光流加合成，不含上传、读回及呈现。四组各自相对原版的变化率再取中位数。

| agree_both | T600 P50 / P95 | Radeon P50 / P95 |
|---|---:|---:|
| 2× | +4.59% / +4.54% | +3.47% / −0.48% |
| 4× | +11.64% / +11.62% | +9.24% / +13.25% |

短测 P95 受波动影响。joint_both 在 4× 增加约 61%～63% 中位耗时，verify_next 增加约 18%～20%。现有结果不支持将本次方法合入。仍未验证改变光流估计阶段的采样中心能否改善网格敏感性。

外部 compare.png 选取局部改善及退步实例。按 48×32 区域内最大通道误差均值的变化筛选位置，展示周围 128×80 像素。右栏按 RGB 平均绝对误差变化着色，超过 8 色阶才标注。我的世界画面取自 [Ottoro Labs](https://huggingface.co/datasets/ottorolabs/ottoro-action-telemetry-minecraft)，CC BY-NC 4.0，仅供本地非商业评测。

## 复现

原始结果在仓库外 .test-tmp/frayxel-edge084。复用前两轮外部目录 frayxel-scenes084、frayxel-grid084 校验基准。从仓库根目录用新目录执行。

~~~powershell
$t = (Resolve-Path ../.test-tmp).Path
$py = Join-Path $t 'frayxel-dev/python/python.exe'
$env:PYTHONPATH = "$t/frayxel-wall084;$((Get-Location).Path)"
$p = Join-Path $t frayxel-edge084-replay
& $py -m experiments.edge_interp.build $p "$t/frayxel-check084/sdk/Release"
& $py -m experiments.edge_interp.bench $p screen 1 screen joint_start joint_next joint_both verify_start verify_next agree_start agree_next agree_both
& $py -m experiments.edge_interp.bench $p grid 1 grid1 agree_both wide_both reuse_next
& $py -m experiments.edge_interp.bench $p grid 0 grid0 agree_both wide_both
& $py -m experiments.edge_interp.bench $p hd 1 hd1 agree_both
& $py -m experiments.edge_interp.bench $p hd 0 hd0 agree_both
& $py -m experiments.edge_interp.timing $p time agree_both joint_both verify_next
& $py -m experiments.edge_interp.adjacent $p
& $py -m experiments.edge_interp.report $p "$p/results"
& $py -m experiments.edge_interp.gallery $p
& ./experiments/edge_interp/sheet.ps1 $p
~~~
