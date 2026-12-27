# 原时刻的局部匹配修复

D3D11 标准档 SDR，v0.8.4 源码 ea8e3e5。保留 flat 供进一步核查。连续三对墙缝的位移和线条对比度均有改善，变速时仍会错位。未接入正式版。

## 设计和筛选

与[早期边缘修正](../../docs/benchmarks/motion-edge/)、[全局转镜](../camera_turn/)和[加速度补偿](../turn_accel/)对照。本轮只在外部测试 DLL 替换 Estimate。没有增加纹理和调度，未用历史，合成、HUD 和插帧时刻沿用原版。所有录像使用同一套参数。

- [第一组](local.hlsl)用投影的局部导数修正 3×3 取样位置。coarse 在 1080p 的 1/16 层应用，middle 在 1/8 层应用，wide 在 1/8 层改用更宽的转镜采样。个别缝上的位移正确但线条仍淡。
- [第二组](ridge.hlsl)检查相邻行列的亮度变化。ridge 仅用原转镜估计，dual 额外计算宽范围估计，仅在前者无效时选用后者。mix 在弱轮廓上再用第一组检查。过早排除平滑区域，可能使同一条边两侧不连续。
- [后两组](run.py)在 1/16 层保留双范围估计，取消轮廓强度下限，用当前解与候选的 5×5 亮度匹配代价决定是否替换。link、clean 要求代价足够低或相对改善足够大。fill 降低低误差区的切换门槛，soft 叠加 clean 条件。flat 将最终候选的绝对代价上限收紧到 0.40。
- flat 使用中心范围 10×6 和较宽范围 16×6 两组取样，按[原方法](../camera_turn/yaw.hlsl)拟合水平转动。投影点与原解相距至少 2 个本层像素，且距边缘至少约 3 像素才重查。尝试水平 ±2、竖直 ±1。含距离惩罚的代价需低于原始无惩罚代价的 85% 减 0.025，原值低于 0.45 时放宽到 96% 减 0.008。
- T600 上筛选 11 个候选。fill 使急转总平方误差下降 0.97%，最差一张却增加 11.77%，另有历史实录增加 8.94%。flat 在三对墙缝恢复的前提下压低了最差退步，牺牲了平均收益。

## 结果

[评分表](results/scores.csv)内 base 是原版，verify 是此前固定时刻全局估计。逐项核对两次运行的 base 原始数据相同。正值表示按总和计算的相对误差降幅，不能直接等同于主观改善。以下成对数值按 T600 / AMD 1638 排列。

| flat 相对 base | 每卡张数 | RGB 平方误差降幅 | 改善 / 退步 / 持平（T600） | 最差增幅 |
|---|---:|---:|---:|---:|
| 急转中点 | 184 | 0.311% / 0.307% | 59 / 53 / 72 | 2.01% / 2.05% |
| 慢速中点 | 80 | 0 / 0 | 0 / 0 / 80 | 0 / 0 |
| 历史 26 段 | 104 | 0.299% / 0.292% | 24 / 10 / 70 | 0.77% / 0.72% |
| 重复纹理 | 42 | 0.095% / 0.218% | 7 / 2 / 33 | 0.013% / 0.016% |

- [急转实录](../wall_turn/)的 92 个时刻分别测输入间隔 2、4 帧，仅取中点。固定背景区域绝对灰度误差下降 0.50% / 0.51%，但绝对灰度差至少 24 的像素数增加 0.052% / 0.075%。两卡各 8 张平方误差增加超过 1%。相对 verify，flat 全帧总平方误差增加约 0.30%。最差帧仍是第 354 帧 4×。
- [相邻原帧](results/trace.csv)没有真实半帧。第 356→357、357→358、358→359 的缝水平位移约 −217、−246、−169 像素。两卡 flat 的前向中位数为 −216、−246、−168。T600 上列均值对比度从 3.86、4.89、6.80 增至 50.06、50.22、48.38。该指标仅用于此处深色竖缝，不能验证位置。
- [真实中点对照](results/position.csv)来自 T600，在原图 y=270…459 的 550 像素宽裁剪中查找最暗列。第 357、358、359 帧真实横坐标依次为 1404、1158、988，flat 为 1388、1196、1046。第 357 帧的缝仍很淡。第 358、359 帧更清楚，仍偏右 38、58 像素。原版有淡化双边，最暗列不代表唯一轮廓。
- [计时](results/timing.csv)统计整批 GPU 光流与合成之和。每个场景交错预热 6 轮、实测 24 轮，各取中位数后计算配对差及百分比，再对 6 个场景取中位数。急转 2× 增加 0.020 / 0.090 ms，4× 增加 0.025 / 0.054 ms，常规场景中位变化小于 0.7%。未测实际宿主、其他档位、HDR 和其他后端。

## 额外复测

选定 flat 后才运行下列组别。原素材均已登记，未追加或拷贝录像。

- [九款游戏](results/other.csv)沿用[固定起点](../showcase080/results/sources.csv)，每卡 576 张。原版平方及绝对误差与前次该组逐项一致。两卡都仅鸣潮 10 张评分变化，7 张改善、3 张退步，最差增加 0.67% / 0.31%。
- [其他历史窗口](results/transfer.csv)使用[既有清单](../pan_luma/results/windows.csv)排除筛选起点后的 265 批，T600 的 4× 共 795 张，51 张像素有变化，28 张改善、23 张退步，总平方误差下降 0.053%，最差增加 0.413%。属于同批录像中的其他位置。
- [连续 4×](results/stream.csv)沿用[上一轮连续输入](../turn_accel/stream.py)的顺序与排除范围。T600 共 285 批，37 批有变化，全批平方误差降低 0.105%，时序误差降低 0.068%。其中与筛选窗口错开的 198 批，全批平方误差降低 0.053%，9 批改善、4 批退步。时序误差累计相邻时刻 RGB 有符号重建残差之差的绝对值，含两端真实帧。

## 复现

本机原始数据和截图在仓库外 ../.test-tmp/frayxel-local084。复现使用新的外部目录，依赖同版本带嵌入着色器头文件的 Release、既有素材、frayxel-camera084 和 frayxel-accel084 外部对照数据。设备 1 为 T600，0 为 AMD。按下列顺序从仓库根目录运行。

~~~powershell
$t = (Resolve-Path ../.test-tmp).Path
$p = Join-Path $t 'frayxel-local084-replay'
$v = Join-Path $t 'frayxel-check084/sdk/Release'
$py = Join-Path $t 'frayxel-dev/python/python.exe'
$r = Join-Path $p results
& $py -m experiments.coarse_keep.build $p $v
& $py -m experiments.turn_repair.run $p 1 first "trace,wall,game,pan" coarse middle wide
& $py -m experiments.turn_repair.run $p 1 second "trace,wall,game,pan" ridge dual mix
& $py -m experiments.turn_repair.run $p 1 third "trace,wall,game,pan" link clean fill
& $py -m experiments.turn_repair.run $p 1 last "trace,wall,game,pan" soft flat
& $py -m experiments.turn_repair.validate $p $v flat last
& $py -m experiments.turn_repair.transfer $p
& $py -m experiments.turn_repair.summary $p $r 1/first 1/second 1/third 1/last 0/amd-flat
& $py -m experiments.turn_repair.holdout $p $r flat
& $py -m experiments.turn_repair.transfer $p $r
& $py -m experiments.turn_repair.position $p $r
~~~

images-flat 抽样逐像素核对基准与原 DLL。adj 图为前帧、base、flat、后帧。其他图为真实中间帧、base、flat。better 和 worse 取平方误差变化最大的 320×200 区域。
