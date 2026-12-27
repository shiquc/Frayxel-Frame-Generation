# 小目标区域限制纹理选择

基线为 ea8e3e5 的正式内嵌着色器，D3D11 标准档 SDR。双卡结果依次为 T600 Laptop（1）和 Radeon Graphics 1002-1638（0）。负值代表误差下降。平方误差的百分比不能解释成肉眼画质百分比。

## 方案

- [local](run.py) 在上一轮 [period](../texture_period/) 上保留原 FP16 搜索亮度、局部重复判断和权重。在原横竖十字的 17 个位置用[同一组采样](local.hlsl)比较两端亮度差与一半的纹理强度差，取较大者。超过 5/255 计为变化，变化点不超过 6 且峰值至少 9/255 时判作局部变化。不依赖具体游戏或界面位置。
- 同一轮搜索记录纯亮度和加入纹理后的最优运动，亮度评分含运动先验。只在判为局部变化时要求纹理候选的亮度代价差不超过 8% 且不超过 0.10，否则采用纯亮度结果。该区域的零运动亮度代价为零时直接保留静止。搜索范围仍由加入纹理后的评分控制，与之前全局使用[亮度限制](../texture_margin/)的实现不同。
- [veto](control.py) 在相同区域把纹理权重直接归零。观察到气泡漏判后，另做 [outer](outer.py) 对照。保留 veto，当中心变化峰值达标且[外围](outer.hlsl) 12 点至少 9 点变化不超过 5/255 时也归零。veto 只复测三段录像，每段五窗 200 张，每卡合计 600 张。outer 是观察到失败案例后提出的额外实验。先测相同三段，再补跑其余实录，不重复计算前三段。
- 沿用[原清单](../texture_check/results/plan.csv)及[评分定义](../texture_check/TEST.md)。主测 43 段录像、31 组、86 窗，每卡 2064 批、3440 张。2× 和 4× 共享部分真实帧，两卡复用素材。另测 8 段的 22 个风险窗口每卡 880 张，最初十款另计每卡 640 张。全部为既有素材回归，主测、风险和最初十款分别统计。
- 复用前一轮基线。每个窗口及倍率重跑首批，核对六项评分。中断后续跑主测剩余 26 窗，已完成 60 窗和部分窗口的数据保留。重新计算的重叠部分逐行一致，合并后对照全部帧键核验顺序和数量。最初十款重新渲染基线并逐行核对。两卡通过三种尺寸同帧不变及 2×、4× 中点一致性检查。

## 组合方案回归

| [主测](results/overall.csv) | period | local |
| --- | --- | --- |
| 总平方误差 | -0.181% / -0.179% | -0.172% / -0.173% |
| 强边缘误差 | -0.148% / -0.169% | -0.137% / -0.157% |
| 时序误差 | -0.139% / -0.144% | -0.132% / -0.138% |
| 31 组中改善组数 | 28 / 25 | 26 / 26 |
| 单张退步超过 1% | 321 / 323 | 307 / 322 |
| 最长连续退步批数 | 6 / 6 | 6 / 6 |

- [最初十款](results/original.csv)在两卡逐游戏汇总均改善，误差合计下降 0.268% / 0.290%。[主测分游戏](results/games.csv)中无畏契约下降 0.193% / 0.166%，Minecraft 增加 0.003% / 0.009%。AMD 的地铁跑酷与黑神话悟空增加 0.156% 与 0.116%。另见[分布](results/spread.csv)、[逐倍率](results/rates.csv)和[逐窗](results/windows.csv)。
- 按[传送带窗口](results/belts.csv)统计，388 起的 2× 误差从 period 的 +0.101% / +0.086% 变为 +0.064% / +0.049%，1197 起仍有 +0.606% / +0.603%。另三窗 2× 合计下降 0.170% / 0.131%。[两像素合成格子](results/local/)上升 0.125% / 1.880%，一像素持平。

## 界面复核

| [另三窗合计](results/targets.csv) | period | local | veto | outer |
| --- | --- | --- | --- | --- |
| 地图指针 | +2.637% / +2.619% | +0.365% / +0.436% | +0.459% / +0.444% | -0.017% / -0.043% |
| 模拟人生 3 | +0.797% / +0.911% | +0.747% / +0.800% | +0.833% / +0.497% | +0.914% / +0.606% |
| 传送带 | -0.104% / -0.087% | -0.127% / -0.114% | -0.111% / -0.112% | -0.075% / -0.072% |

- [网格读回](inspect_grid.py)只用于检查检测条件，在独立着色器中把标记写入运动网格，不使用这一路 RGB 评分。[T600 结果](results/flags.csv)中，地图起点 96 的 1/4 层裁区仅 5 格触发，起点 149 的气泡裁区 144 格中 23 格触发，35 格因变化点超过 6 个而未触发。气泡内部一些格子的 17 点同时变化。触发不代表实际改变了最终运动。
- [复测警示](results/by_rate.csv)中，地图指针在 outer 的另三窗接近持平，但气泡仍有明显退步。两类问题需要区分。图片复用上轮 T600 的时间和坐标，重新核对全部整帧评分。截图位于仓库外，crops 下为真实、正式、period、local、veto 五列，[索引](results/examples.csv)含整帧相对误差。局部观感和整帧变化可能不同。
- [同位置裁区复算](results/regions.csv)使用每列 256×152 像素，逐像素核验两套截图的真实帧与正式版相同。outer/pictures 下的[三列对照](results/outer/examples.csv)依次是实际中间帧、正式版、outer。地图起点 96 的 2× 和起点 229 的 4× 中点，outer 裁区与正式版逐字节相同，指针双影仍存在。起点 149 的 2× 对话气泡区域，任一通道绝对误差超过 32 的像素由正式版 1509 个增至四种实验方案的 1751 个。

## 外围判断补测

- [完整对照](results/outer/comparison.csv)中，outer 总平方误差下降 0.154% / 0.147%，[31 组中改善](results/outer/spread.csv) 28 / 26 组。最初十款两卡逐游戏均改善，合计下降 0.264% / 0.285%。参考[分游戏](results/outer/games.csv)、[逐片段](results/outer/windows.csv)、[风险复核](results/outer/risk.csv)和[最初十款](results/outer/original.csv)。
- [逐帧配对](results/outer/transitions.csv)以相对正式版误差增加超过 1% 为界。对比 period，T600 原 321 张中有 144 张回到线内，另新增 63 张，余下共 240 张。Radeon 原 323 张中有 137 张回到线内，新增 62 张，余下共 248 张。同时改善超过 1% 的帧也由 780 / 780 张降至 599 / 594 张。这是指标变化，不能直接推断有多少肉眼可见的退步。
- 最长连续退步两卡均为 9 批。T600 出现在 Mario Kart Tour 的 2×，起点 219 至 235，连续段内最大增幅 0.915%。Radeon 出现在 Gardenscapes 的 2×，起点 438 至 454，连续段内最大增幅 0.875%。两次连续退步期间均无单批增幅超过 1%。
- 结论为 outer 对减少小目标区域较大退步有价值，地图指针的双影和整块气泡的失真仍未解决。保留候选，不改正式 SDK。没有测试其他档位、后端、HDR 和实际宿主。

## 性能

固定四对 1080p 实录，比较正式版与一种候选，逐轮交换顺序，预热 8 轮后正式 24 轮，检查输出一致。GPU 计时包含光流和合成，不含编译、上传、读回与显示。先算每个场景的中位数，再对各场景差值和比例分别取中位数。两种候选各测一轮，各自重测正式版，结果不是实际游戏帧率。

| 方案 | T600 2× | T600 4× | Radeon 2× | Radeon 4× |
| --- | --- | --- | --- | --- |
| [local](results/local/) | +0.091 ms / 4.97% | +0.097 ms / 3.58% | +0.333 ms / 7.91% | +0.375 ms / 6.16% |
| [outer](results/outer/) | +0.074 ms / 4.02% | +0.076 ms / 2.88% | +0.207 ms / 4.92% | +0.191 ms / 3.08% |

## 复现

保留上一轮外部构建、基线和纹理实验数据。在仓库根目录用同卷的新外部目录，顺序执行以分开 GPU 计时。原始数据在 ../.test-tmp/frayxel-local085，tail 是续跑分段，统计只读合并后的 main。outer/card0 和 outer/card1 是按卡拆分的补测结果，合并时检查全部帧键，没有把首次三段重复计入。

~~~powershell
$t = (Resolve-Path ../.test-tmp).Path
$py = "$t/frayxel-dev/python/python.exe"
$env:PYTHONPATH = "$t/frayxel-wall084;$((Get-Location).Path)"
$p = "$t/frayxel-local085-repeat"
& $py -m experiments.texture_local.run $p
& $py -m experiments.texture_local.control $p
& $py -m experiments.texture_local.inspect_grid $p
& $py -m experiments.texture_local.outer $p
& $py -m experiments.texture_local.report $p
& $py -m experiments.texture_local.examples $p
& $py -m experiments.texture_local.outer_check $p
& $py -m experiments.texture_local.crops $p
& $py -m experiments.texture_local.extend $p 0
& $py -m experiments.texture_local.extend $p 1
& $py -m experiments.texture_local.extend $p
~~~
