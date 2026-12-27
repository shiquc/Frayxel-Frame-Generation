# 转头修复跨场景复测

对照 ea8e3e5（v0.8.4）与 turn_repair 的 flat。D3D11 标准档 SDR，保持插帧时刻不变。设备 1 为 T600 Laptop，0 为 Radeon Graphics 1002-1638。未重测耗时。

## 样本和口径

[10 段素材](results/inputs.csv)覆盖无畏契约、绝地求生、只狼、赛博朋克 2077、极限竞速地平线 5、燕云十六声、我的世界和鸣潮。新登记 6 段，另 4 段换用未测区间。我的世界两段来自 [Ottoro Labs](https://huggingface.co/datasets/ottorolabs/ottoro-action-telemetry-minecraft)，按 CC BY-NC 4.0 作本地非商业评测。

先按原片筛选，再跑 GPU。每隔两帧在 320×180 灰度图上跟踪相距四帧的特征点，按水平位移、垂直位移和运动一致性排序。每段取 16 个横移高分窗口和 4 个估计位移较小的对照窗口。跟踪失败也可能被归入对照。样本偏向横移，不代表游戏中的发生频率。

[固定中心帧](results/picks.csv)从零计数。2× 取中心前后各一帧，4× 取前后各两帧，分别用被留出的 1、3 张原片帧作参考。两个倍率共享窗口，每卡 800 张输出。下表按全帧 RGB 平方误差判断，降幅为 1 减实验版误差总和与基准误差总和之比，分辨率和原始误差大的画面权重更高。百分比不等于主观画质增幅。

| 设备 | 倍率 | 完全相同 | 误差下降 | 误差上升 | 总误差降幅 |
| --- | --- | ---: | ---: | ---: | ---: |
| T600 | 2× | 180 | 11 | 9 | 0.01498% |
| Radeon | 2× | 180 | 11 | 9 | 0.01444% |
| T600 | 4× | 456 | 83 | 61 | 0.06269% |
| Radeon | 4× | 456 | 78 | 66 | 0.06162% |

两卡合计各倍率后的降幅分别为 0.05453% 和 0.05351%。2× 没有一张误差变化超过 1%。4× 的下降超过 1% 和上升超过 1% 分别为 T600 9 张和 2 张、Radeon 7 张和 3 张。详见[分组统计](results/summary.csv)。

## 画面核对

- 无畏契约 v10035 第 113 帧，4×。绿色线条溢出屏幕边框的部分减少，边缘仍糊。T600 全帧误差下降 2.89%。
- 绝地求生 p131371 第 1209 至 1211 帧，4×。同一组中误差先降 3.05%，后升 4.57% 和 3.87%。中间帧烟雾旁的深色墙边更难辨认，文字重影也仍在。
- 极限竞速地平线 5 第 294 帧，2×。两版输出相同，该段每卡 80 张均相同。

截图取自 T600。对比页在测试后挑选示例，黄框标出 240×152 裁剪位置，优先展示区域误差变化绝对值最大的地方。两版相同时取中心。三列依次为原片参考、基准、实验。未锐化。

另取同一批中心左右各一对真实相邻帧，T600 做 2×。[400 对](results/adjacent.csv)中，60→120 有 5/280 对输出改变，30→60 有 14/120 对改变。若要求超过 1% 像素至少一个 RGB 通道差值大于 8，则分别为 2 对和 11 对。没有真实中间帧，只判断是否改变。局部收益不稳定，暂不合入。

## 复测

沿用 turn_repair 已生成的 .test-tmp/frayxel-local084 下的 probe.dll 和 flat.hlsl、原录像及显卡顺序。查重表已登记本轮区间，复测直接使用固定清单。以下从仓库根目录执行，使用新的输出目录。

~~~powershell
$t = (Resolve-Path ../.test-tmp).Path
$py = Join-Path $t 'frayxel-dev/python/python.exe'
$env:PYTHONPATH = "$t/frayxel-wall084;$((Get-Location).Path)"
$p = Join-Path $t 'frayxel-scenes084-replay'
New-Item -ItemType Directory $p -ErrorAction Stop
Copy-Item experiments/turn_scenes/results/picks.csv,experiments/turn_scenes/results/inputs.csv -Destination $p
& $py -m experiments.turn_scenes.run $p test
& $py -m experiments.turn_scenes.adjacent $p
& $py -m experiments.turn_scenes.live $p
& $py -m experiments.turn_scenes.report $p "$p/results"
& $py -m experiments.turn_scenes.adjacent $p "$p/results"
& $py -m experiments.turn_scenes.viewer $p
~~~

本次逐帧数据、原始裁剪和 compare.html 保留在仓库外的 .test-tmp/frayxel-scenes084。adj 前缀的四联图依次为前帧、基准、实验、后帧。
