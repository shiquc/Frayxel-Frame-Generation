# 快速横移与两层亮度精度

2026-12-23，Windows x64，v0.7.5（3b80a85），D3D11 标准档 SDR，Release。设备 1 为 NVIDIA T600 Laptop GPU（577.03），设备 0 为 AMD Radeon Graphics（1002-1638，25.8.1）。使用仓库外的实验 DLL 和独立着色器，正式代码保持原样。表中双卡数据按 T600 / AMD 排列。误差相对各卡正式版，负值表示误差下降。没有把不同显卡的相同输入当作独立镜头。

## 先查原因

[便携报告](../native_luma/reports/)中 RTX 5060 和 T600 在合成横移 4× 出现约 +15.84% 的全图 RGB 平方误差增幅。本机 D3D11 复现的原版、两层版整批输出摘要与各自便携数据相同。RTX 5060 在这个样例的两版摘要也均与 T600 相同。以下内部网格只在本机两卡回读。

1. 画面每步向左 23、向上 2 像素。两端相差 92 和 8 像素，在 1/32 粗层约为 (−2.875, −0.25)，处于 ±4 的常规范围内。关掉远距离搜索后两版各自的输出摘要均不变。见[初始网格](results/initial-1.csv)和[另一张卡](results/initial-0.csv)。
2. 8 位亮度的小数误差会通过逐层缩小传到上层。T600 的最粗 15×9 网格只有 (3,1) 不同。反向 9×9 整数搜索最初都选 (+3,0)，但中心 5×5 的备选从 (0,−2) 翻成 (−2,0)。原版与最优解的距离为 √13，小于 4，未触发偏好短位移的复核。两层版距离为 5，复核后选中短位移，反向预测从向右 96 变成向左 64 像素。AMD 的两个备选次序相反。见[单格追踪](results/cell.csv)，traceA 和 traceB 四列依次是反向最佳及中心备选的 x、y，单位为粗层像素。cost 和 trace 数值行是调试输出，不能用来评价插帧画质。
3. T600 从粗到细的差异格数为 1、16、140、438、2355、10209，含低层自身的量化差异。只把这个粗格的反向水平分量换回原版，两层版整批平方误差由 19.190 亿降到 16.502 亿。反向实验让原版从 16.566 亿升到 19.132 亿。见[单点干预](results/diag-1.csv)。固定坐标仅供诊断，所有候选均不使用游戏名、坐标或真实中间帧作决策。

## 独立候选

- base 是原版。ref 为同算法带网格读回的探针。two 为[最细两层 8 位](../luma_layers/)，其余亮度和光流仍用 FP16。
- [粗层筛选](kernels.py)先试关掉短位移复核、双向一致时直接保护、不同采样间距和正反向互查。guard 要求两个方向的整数最优解恰好相反，水平绝对值至少 3，垂直至多 1，双向代价均小于 0.5。它在目标样例有效，但 T600 在每步 19 像素的水平重复图案上相对 two 的平方误差增加超过 10 倍，放弃。
- [verify](verify.hlsl)在上述歧义处用现有 1/8 亮度层重查长短两个候选。对两者各取 ±2 范围内的 9 点匹配，长位移需满足代价加 0.01 仍小于短位移的 80%。strict 进一步收紧。原样例改善明显，但 verify 在两卡的 652 批实录中均与 two 逐字节相同，不能解决实录退步。
- [split](build.py)在前两层各写一份 FP16 亮度供下一层缩小，运动搜索读 8 位。保留了正式版粗层输入，1080p 额外纹理净载荷 9.89 MiB。该数值相对 two，未计驱动对齐。
- [fused](fused.hlsl)每线程算 2×2 输入块，同时写两层 8 位和一份半尺寸 FP16，后续从这份 FP16 继续缩小。使用半精度往返和显式均值，省一次调度，1080p 额外净载荷约 1.98 MiB。显式平均与硬件过滤的舍入不保证相同，实测部分网格仍有差异。奇数边界按原规则钳位。

## 录像选择与评分

先按 SHA-256 和[登记清单](../game_library/tested.csv)核对 26 个文件。[输入扫描](results/scan.csv)每 8 帧取连续 5 帧，共 1612 个候选。仅使用原片缩至 480×270 的跟踪点估计横移，未查看任何算法输出。每段取分数靠前且相隔至少 16 帧的窗口，再补靠近片段中部的对照。[主集](results/windows.csv)含 291 个起点，都测 2× 和 4×。早期 8 段使用前轮裁剪方式，长边至多 1920，另 18 段长边至多 1280。

[扩展集](results/adjacent.csv)取扫描中快速窗口和两侧相邻 4× 窗口，去掉已选起点，增加 70 批。快速定义为折算到 1920×1080 的水平位移至少 48 像素，超过垂直位移的两倍，同向位移支持点至少占全网格 25%。共 74 批 4× 满足此条件，属于 361 批 4× 的子集。相邻窗口可能共享端点，2× 和 4× 也有重叠。录制压缩、镜头内不同物体和跟踪误差均可能影响结论。

每卡共 652 批、1374 张真实中间帧，独立双帧重置。每批以全图平方误差相对变化比较最差窗口，汇总先累计误差再求变化率。另记录绝对误差、原帧灰度 3×3 极差至少 32 的边缘绝对误差、相邻帧残差变化的绝对值之和。后两项与历史运动边缘口径不同。versus_two 为相对 two 的输出绝对差总和。按原始窗口复跑 two 时每 25 批和所有有变化的批次均核对先前分数。

## 画质结果

相同窗口配对，表中每个单元格为 T600 / AMD。汇总看全图 RGB 平方误差之和，最差看各批全图平方误差最大增幅。相对正式版的正值表示退步，不等于人眼感知的损失百分比。快速子集没有额外计入 4× 总数。

| 样本 | 方案 | 汇总变化 | 增加超过 1% 的批数 | 最差单批 |
| --- | --- | ---: | ---: | ---: |
| 2× 291 批 | two | −0.0295% / −0.0131% | 8 / 8 | +7.03% / +6.65% |
| | split | +0.0004% / −0.0018% | 1 / 1 | +1.25% / +3.04% |
| | fused | −0.0124% / −0.0018% | 1 / 1 | +1.47% / +3.04% |
| 4× 361 批 | two | −0.0248% / −0.0079% | 11 / 13 | +10.20% / +3.69% |
| | split | +0.0014% / 约 0% | 0 / 0 | +0.44% / +0.77% |
| | fused | −0.0172% / 约 0% | 2 / 0 | +1.58% / +0.77% |
| 4× 快速 74 批 | two | −0.0298% / +0.0204% | 3 / 5 | +3.26% / +1.87% |
| | split | +0.0089% / +0.0073% | 0 / 0 | +0.23% / +0.24% |
| | fused | +0.0090% / +0.0073% | 0 / 0 | +0.97% / +0.24% |

主要变化是减轻个别窗口的退步。快速子集 fused 的边缘绝对误差变化 −0.0262% / −0.0033%，时序误差变化 −0.0075% / +0.0063%。两张卡上分别有 35 和 31 批平方误差比正式版小，其余批次略高。全片均值不能支持普遍提升画质的结论。

[原版和两层对照](results/real-1.csv) · [AMD 对照](results/real-0.csv) · [相邻窗口 T600](results/follow-1.csv) · [相邻窗口 AMD](results/follow-0.csv) · [合并版 T600](results/fused/check-fused-1.csv) · [合并版 AMD](results/fused/check-fused-0.csv)

### 局部复查

[局部评分与坐标](results/fused/gallery.csv)选取 two 相对正式版误差增加最多的 192×120 格。对比顺序为原录像、正式版、two、fused。截图留在外部实验目录。合成样例用程序生成的已知中间帧。属于事后挑选的诊断画面。

- T600 的 14 号录像第 516 帧起，4×。第 519 帧左上角观众席纹理在 two 下明显错位，fused 接近正式版。整批相对正式版从 +3.26% 变为 −0.09%。最粗层的 5 个差异格全部恢复，最细层位移差至少 32 像素的格数从 2548 减至 568。
- AMD 的 1 号录像第 28 帧起，4×。第 29 帧局部亮斑有破碎。整批从 +1.87% 降至 +0.10%。最粗层的 7 个差异格全部恢复，最细层位移差至少 32 像素的格数从 12128 减至 1382。两张卡的样本都说明粗层精度值得保护。见[网格读回](results/fused/grids.csv)。

### 合成与已知平移

复用便携图案，4× 改变横移速度、方向和垂直分量共 94 批，包括 1 个精确静帧。另将 8 个游戏原帧放大后做 8 组已知平移共 64 批，单独计分，不作为游戏实录。见[输入生成](sweep.py)、[T600](results/fused/sweep-1.csv)、[AMD](results/fused/sweep-0.csv)。

- 原始横移样例，T600 从 two 的 +15.84% 降至 fused 的 −0.28%。AMD 从 −13.65% 变为 −0.08%，该卡在此例中原有的偶然改善也随之消失。
- 94 批重复图案，fused 相对正式版汇总 +0.43% / −0.007%，最差 +17.76% / +0.26%。T600 在每步反向 64、垂直 2 像素的样例仍有 4 个最粗格不同。另有 3 批也超过 +5%。split 最差 +0.28% / +0.26%。[舍入诊断](results/fused/rounding.csv)更换截断或舍入方式会改变误差分布，尚未找到两卡通用且与纹理采样等效的计算方式。调试表中空白层号表示该尺寸没有第六层。
- 64 批已知平移，two 最差 +5.62% / +7.85%，fused 最差 +4.09% / +0.62%。合成指标不能外推到所有高速镜头。

## GPU 性能和功能检查

1080p，分别对照原版、two 和一个候选。7 个便携窗口取第 380 帧起，另选 17 号 64、1 号 32、19 号 240 和 14 号 480 四个大幅运动起点。两倍率各 11 个窗口，每版预热 8 批、测 24 批，轮换提交顺序并检查重复输出一致。GPU 时间戳覆盖一次输入对的光流与全部中间帧合成，不计上传、回读和显示。另测两组合成图案，不混入下表。

毫秒列汇总各方案同一行的 264 批，百分比先按同窗口同卡分别算 P50 或 P95 变化，再取窗口变化率中位数。百分比无法直接由汇总毫秒列相除复算。使用[合并版同期计时](results/fused/time-fused.csv)，顺序为原版 / two / fused。

| 显卡 | 倍率 | P50 毫秒 | P95 毫秒 | two 对原版 P50 | fused 对原版 P50 | fused 对原版 P95 | fused 对 two P50 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| T600 | 2× | 2.038 / 1.563 / 1.549 | 2.632 / 2.013 / 1.967 | −21.01% | −21.65% | −24.49% | −0.94% |
| T600 | 4× | 3.000 / 2.610 / 2.592 | 3.715 / 3.190 / 3.164 | −13.85% | −14.39% | −14.52% | −0.78% |
| AMD | 2× | 4.191 / 3.483 / 3.508 | 4.655 / 3.730 / 3.736 | −16.20% | −15.65% | −15.84% | +0.84% |
| AMD | 4× | 6.364 / 5.505 / 5.566 | 8.214 / 7.021 / 7.002 | −12.66% | −11.65% | −11.87% | +1.02% |

44 组实录 P50 均低于原版，P95 有 43 组低于原版。按首轮 P95 高于原版或比 two 增加超过 3% 选出 6 组[加测](results/fused/repeat.csv)，每版每组 96 批。对原版的 P50 和 P95 均下降。相对 two，T600 两组 2× 的配对 P50 变化中位数为 −0.76%，AMD 四组 4× 为 +2.32%。AMD 17 号 4× 的 P95 从 5.826 升到 6.105 毫秒，增幅 4.79%，没有保证每个分位点都在 3% 内。

[split](results/split/time-split.csv) 相对同期 two 的 P50 在 T600 增加 7.88% / 4.22%，AMD 增加 11.85% / 7.79%（按 2× / 4×）。[verify](results/verify/time-verify.csv) 在实录上相对 two 的配对 P50 变化均不到 1%。AMD 合成每步 19 像素的首轮中 two 和 verify 都有耗时尖峰，[每版 64 批复测](results/verify/repeat.csv)未重现首轮幅度，两版 P95 分别为 6.09 和 6.31 毫秒。

[兼容性](results/fused/compat.csv)共 32 项通过。额外在实验副本中为标准档 SDR 混合模式装载合并着色器，跑默认和显式混合模式 V2、标准档及性能档纹理测试。641×359 的 HDR10 PQ、scRGB 默认 6× 纹理与原版逐字节一致。另测奇数尺寸 2×～6× 静帧与运动，每卡各 10 组，独立纹理接口与离线探针一致。

**结论**　保留 fused 作为真实镜头中降低两层量化风险的候选。暂缓合入，优先在其他显卡和后端重复验证极端纹理与慢帧。未在 RTX 5060、B580、D3D12 或 Vulkan 上运行本次修复。未验证原生 HDR 游戏和显示链路、长时间负载。上轮便携包只含原版与 two。

## 复现

仓库根目录，使用原 Python 测试环境、MSVC 和 CMake。$tmp 为素材根目录，$rel 为同版 Release，$layers 为前轮含 compat 的 D3D11 两层实验构建。$work、$w2、$w3、$w4 为四个新的外部目录，分别对应 results 根、verify、split、fused。这里只保留 CSV，完整纹理和场景图片留在仓库外。扫描表 prior 为本轮补登记前的值，重跑后同一区间会显示已登记。

```powershell
foreach ($folder in @($work,$w2,$w3,$w4)) {
    python -m experiments.pan_luma.build $folder $rel
}
python -m experiments.pan_luma.select $tmp $work
python -m experiments.pan_luma.probe $work initial
python -m experiments.pan_luma.probe $work diag ref cost16 cost8 force break16 noinner dual tie recip
python -m experiments.pan_luma.probe $work match ref pair guard axis trace16 trace8
python -m experiments.pan_luma.probe $w2 verify ref two verify strict traceA traceB
python -m experiments.pan_luma.probe $w3 split ref two split
python -m experiments.pan_luma.probe $w4 fused ref two fused
python -m experiments.pan_luma.trace $work $w2 $w3 $w4
foreach ($c in 1,0) { python -m experiments.pan_luma.real $tmp $work $c real }
python -m experiments.pan_luma.follow $tmp $work
python -m experiments.pan_luma.sweep $tmp $work
python -m experiments.pan_luma.sweep $tmp $work $w2
python -m experiments.pan_luma.sweep $tmp $work $w3 split
python -m experiments.pan_luma.sweep $tmp $work $w4 fused
foreach ($m in 'verify','split','fused') {
    $dir = @{verify=$w2;split=$w3;fused=$w4}[$m]
    foreach ($c in 1,0) { python -m experiments.pan_luma.confirm $tmp $work $dir $c $m }
    python -m experiments.pan_luma.gallery $tmp $work $dir $m
    python -m experiments.pan_luma.timing $tmp $work $dir $m
}
python -m experiments.pan_luma.timing $tmp $work $w2 verify --repeat
python -m experiments.pan_luma.timing $tmp $work $w4 fused --repeat
python -m experiments.pan_luma.rounding $tmp $work $w4
python -m experiments.pan_luma.compat $w4 $rel $layers
python -m experiments.pan_luma.report
```

最后一行直接复算归档数据。网格追踪脚本会核对本机历史便携报告摘要，其他设备预期有差异。
