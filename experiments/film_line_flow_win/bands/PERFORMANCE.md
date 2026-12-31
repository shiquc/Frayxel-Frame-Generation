# 性能档接入评估

**暂不把模式 128 作为性能档默认功能发布。** 低开销与局部收益值得保留，但密集栅栏在差速遮挡场景里存在严重误修。未修改正式 SDK。

采用 Windows D3D11 独立测试库的 CPU 输入接口，使用与实时 SDR 性能档一致的性能着色器、半分辨率光流和紧凑亮度格式。在半分辨率光流网格上直接运行上一轮分区校正，不重调阈值。因而 19.5 个网格对应亮度图像素的估计位移上限，相当于约 39 个原图像素。此处评估的是这种直接移植，没有验证正式应用内呈现、其他后端或主观流畅度。

## T600 双档结果

每个窗口先计算 8 位 RGB 整帧平均绝对误差（MAE），再比较校正开关两侧的等权均值。负数表示误差降低。相对各自档位的原始实现比较，不能把两列相减当作两档直接画质差距。

| 2× 样本 | 组数 | 标准档变化 | 性能档变化 | 性能档改善 / 持平 / 退化 |
|---|---:|---:|---:|---:|
| 原始游戏 | 108 | 0 | 0 | 0 / 108 / 0 |
| 游戏背景叠加合成栏杆 | 120 | −7.82% | −17.72% | 113 / 1 / 6 |
| 合成图案及遮挡 | 324 | −6.74% | −8.58% | 161 / 136 / 27 |
| 合计 | 552 | −6.17% | −10.10% | 274 / 245 / 33 |

标准档总计 177 / 359 / 16。两档逐例相对变化中位数均为 0。标准档整帧 MAE 均值从 7.533 降至 7.068，性能档从 7.791 降至 7.004。测试中 444 组含合成内容，各组不是独立游戏，以上不能外推到日常游戏。另用原始游戏中的 72 个窗口测试 6×，两档的五张中间帧在开关前后均逐像素不变，未并入 2× 均值。

## 退化

- 标准档最差样本为 `lines/flat_16_26.5_1`，整帧 MAE +2.75%。混合样本最差 +2.39%。
- 性能档 33 组整帧退化，11 组超过 5%，其中 5 组超过 50%。最差样本 `hold/depth_7_-17.25_0` 的整帧误差从 16.65 增至 30.89，栏杆掩膜外从 5.59 增至 23.16，说明退化波及栏杆间隙或周围画面。真实游戏背景叠加合成栏杆的 120 组中，栏杆区域 MAE 平均下降 26.26%，但最差的整帧变化为 +6.52%。
- 双卡分别调换顺序复跑最差两组合成遮挡，各模式每卡每例重复 3 次且输出稳定。T600 和 AMD 核显分别退化 85.57% / 85.50% 及 77.01% / 76.71%。另外 AMD 复测 48 组偏心混合场景，整帧均值下降 8.94%，最差 +8.55%。
- 单独计时，1080p 五类输入各测 2× 和 6×，每项预热 4 轮、正式 20 轮，以配对 GPU 时间差的中位数比较。6× 每批输出 5 张，T600 增量 0.027–0.081 ms，AMD 0.057–0.135 ms。未计 CPU 传输及呈现。

## 复核

原始性能档数据见 [performance.zip](performance.zip) 和 [校验文件](performance.zip.sha256)，标准档见 [records.zip](records.zip)。样本命名和运行环境见 [分区实验说明](README.md)。在仓库根目录运行下列命令可离线复算。

~~~powershell
$d='experiments/film_line_flow_win/bands'
Expand-Archive "$d/records.zip" build/film091-review-standard -Force
Expand-Archive "$d/performance.zip" build/film091-review-performance -Force
python -B "$d/compare_tiers.py" build/film091-review-standard build/film091-review-performance
python -B "$d/report.py" build/film091-review-performance
~~~

重跑性能档需要本机游戏缓存，显卡索引为本机顺序。

~~~powershell
& "$d/build.ps1"
python -B "$d/test.py" 1 --performance real transfer overlay fresh angles hold lines six
python -B "$d/test.py" 0 --performance fresh angles
foreach ($card in 1,0) { python -B "$d/measure.py" $card --performance }
python -B "$d/recheck.py" --performance
~~~
