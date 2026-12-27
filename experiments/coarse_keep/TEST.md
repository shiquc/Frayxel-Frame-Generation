# 细化时重查粗层候选

结论是有局部收益，暂不合入。相邻原帧的墙缝只修好一部分。全帧误差合计下降，转头样本仍有接近一半单帧退步。两卡均存在，不能只凭一张墙缝截图判断整体画质。

## 方案

以 v0.8.4 源码 ea8e3e5 的 D3D11 标准档 SDR 为基准。沿用原有宽搜索和最终合成，在外部测试 DLL 中只替换 Estimate。1080p 的 1/16、1/8 层进入本次处理，最粗层、稀疏层和最细层不变。没有新增纹理和调度。与[方向复查](../direction/)不同，这次在当前层生成网格时使用未平滑的直接父格。沿用[既有重复纹理](../pan_luma/)检查，避免只看大位移收益。

[实验代码](keep.hlsl)先跑正常细化。若父格位移换算到本层至少 9 像素，与当前解相差至少 3 像素，当前速度低于父格的 87%，且投影在画面内，再检查原候选。反向核对在投影位置读取父格。所有参数对全部录像相同。

- lock 直接覆盖，check 需要双向吻合及亮度代价接近，strict 要求双向吻合再沿主要运动轴重试 ±2 像素内的五个位置。三种只在 AMD 上回读墙缝。
- rematch 同样重试五个位置。双向吻合可放宽代价 0.10，否则需优于当前值 0.14。fast 额外要求父格位移达到本层长边的 7.5%。
- margin 要求候选代价低于原值的 88%，并按是否双向吻合再减 0.02 或 0.20。safe 同时使用 margin 及 fast 的限制。margin 只在 T600 筛选。safe 是本次相对保守的候选。

## 结果

[分层回读](results/trace.csv)取 y=270…459、起点缝固定横坐标上的水平运动中位数。单位为原图像素。T600 第 357→358 帧，实际约 −246，基准从粗层 −224 变成 −116，rematch 为 −246，safe 为 −245。safe 的反向仅 +182，边缘未完全复原。356→357 和 358→359 粗层已偏离，两对仍未恢复。这里直接使用 60 FPS 相邻原帧，缺少真实半帧，仅作定位与视觉对照。

下表每格依次为 T600 与 AMD 1638。全帧 RGB 平方误差降幅按各组总和计算，负值为增加。沿用[转头实录](../wall_turn/)的真实中间帧和评分区域，2×、4× 输入分别间隔 2、4 帧，仅取中点。复用[历史基准](../../docs/benchmarks/balanced/)的 26 段录像，统计全部输出。同一素材重复测量，未进行独立盲测。

| safe 对照组 | 每卡输出 | 平方误差降幅 | 退步张数 | 最差增幅 |
|---|---:|---:|---:|---:|
| 转头 2× | 92 | 0.483% / 0.486% | 36 / 37 | 3.39% / 3.39% |
| 转头 4× | 92 | 0.485% / 0.492% | 44 / 44 | 5.22% / 5.84% |
| 慢速 2× | 40 | 0.003% / −0.005% | 0 / 1 | 0% / 0.12% |
| 慢速 4× | 40 | −0.032% / −0.031% | 8 / 8 | 0.54% / 0.47% |
| 历史基准 2× | 26 | 0.334% / 0.256% | 1 / 1 | 0.03% / 0.13% |
| 历史基准 4× | 78 | 0.519% / 0.445% | 7 / 11 | 0.73% / 0.76% |

- 转头 2×、4× 的固定区域灰度绝对误差分别下降约 1.0%、1.5%。第 441 帧 4× 全帧平方误差下降约 12%，第 796 帧 4× 增加超过 5%。合成重复纹理的 14 批 4× 合计改善，但个别输出增加超过 4%。详见[分组统计](results/scores.csv)与[误差总和](results/totals.csv)。
- [计时](results/timing.csv)用 GPU 光流与合成耗时之和，每对交错预热 6 轮、实测 24 轮。各场景各取中位数，再对六个场景的差值、百分比分别取中位数。常规组复用四个 1080p 和两个 720p 帧对，safe 中位变化在 ±0.26% 以内。转头组中心为 355、441、444、658、796、812。2× 增加 0.007 / 0.042 ms，4× 增加 0.062 / 0.233 ms，即 1.80% / 3.18%。未测实际宿主及其他后端。

合并两种间隔后，转头组每卡 184 张，T600 改善 83 张、退步 80 张，AMD 改善 82 张、退步 81 张。两卡各有 19 张全帧平方误差增幅超过 1%。这些计数包含同一时刻的不同输入间隔，不能推算实际游玩中的发生率。

## 复现

本机原始结果位于仓库外的 ../.test-tmp/frayxel-parent084。复现从仓库根目录运行，使用新的外部目录、同版本含 embedded_shaders.h 的 Release 构建、原有录像和 Python 环境。下列编号 0 对应 AMD，1 对应 T600。

~~~powershell
$t = (Resolve-Path ../.test-tmp).Path
$p = Join-Path $t 'frayxel-parent084-replay'
$release = Join-Path $t 'frayxel-check084/sdk/Release'
$py = Join-Path $t 'frayxel-dev/python/python.exe'
& $py -m experiments.coarse_keep.build $p $release
& $py -m experiments.coarse_keep.run $p 0 trace0 trace lock check strict rematch
foreach ($card in 1,0) {
    & $py -m experiments.coarse_keep.run $p $card "first$card" "trace,wall,game,pan" rematch
}
& $py -m experiments.coarse_keep.run $p 1 select1 "trace,wall,game,pan" fast safe margin
& $py -m experiments.coarse_keep.run $p 0 select0 "trace,wall,game,pan,bench" fast safe
& $py -m experiments.coarse_keep.run $p 1 select1 bench fast safe
foreach ($card in 1,0) {
    & $py -m experiments.coarse_keep.run $p $card "select$card" turns safe
}
& $py -m experiments.coarse_keep.review $p $release safe
& $py -m experiments.coarse_keep.archive $p "$p/results"
~~~

review 在 T600 上逐像素核对所选帧的基准与原始 DLL 输出。在 crops-safe 中，adj 图依次为前帧、基准、实验、后帧。better 和 worse 图依次为真实中间帧、基准、实验。按每帧 320×200 区域内平方误差降幅和增幅最大的窗口分别裁切，仅供定位。
