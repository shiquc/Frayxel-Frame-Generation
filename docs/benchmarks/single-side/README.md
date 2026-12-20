# v0.7.0-dev11 · 单侧取色的 D3D11 实测

**保留 dev6 运行路径。** 205 参数模型在性能版 4× 连续测试中提高了 0.02823 dB，运动边缘时序误差也有下降。但体素场景退步，1080p 每批 GPU 时间增加 32%–70%。缩小模型后开销降低，画质收益也随之消失。所有变体都在独立 DLL 中验证，正式着色器、SDK 接口和外部输入保持原样。

## GPU 上具体做了什么

[构建工具](../../../experiments/side11/build.py)在临时源码副本中嵌入[实验着色器](../../../experiments/side11/side.hlsl)。只改性能版半分辨率纯光流合成。模型参数编译为常量，复用原有调度，无额外历史纹理或运行时读回。原始画面的白色 HUD 保护继续生效。

| 变体 | 方法 |
| --- | --- |
| base | [dev6](../static/README.md) 性能版，4 候选与半分辨率光流 |
| rule | 复用两端颜色误差与运动轨迹偏差，代价较低且相对优势明确时偏向一端 |
| ml | [dev10](../supervision/README.md) 的 15 输入、12 隐藏单元、205 参数模型。额外检查两个方向的回程运动 |
| tiny | [重新训练](../../../experiments/side11/train.py)的 7 输入、4 隐藏单元、37 参数模型。使用两端颜色误差、轨迹偏差、颜色分歧、候选与基线差异、时间位置，无额外纹理采样 |
| bias / soft | 分别将原残差偏置系数从 0.175 调至 0.235 / 0.115，测试增强或减弱原有单侧偏好 |

前三种单侧实验在两端最大通道差至少 20/255 且候选与基线相差至少 8/255 时判断。只接受唯一通过的一端，取该端与基线的均值。复用着色器内的亚像素采样位置、颜色与反向位置，和 dev10 离线实现中的双线性采样及量化顺序有细微差异。tiny 沿用 dev10 的 160 组自制分层场景与 555,077 个决策样本，回归镜头不进入训练。

## 连续画质

Windows x64 Release，NVIDIA T600 Laptop GPU，性能版 4×，FP16 亮度。15 段镜头共 289 个连续批次、867 个生成帧。按全部 RGB 通道平方误差汇总 PSNR，再对照基线。边缘时序 MAE 统计含原帧交界的有符号残差变化，越低越好。每批的基线平方误差、边缘绝对误差与边缘像素数均和 dev6 存档一致。

| 方法 | 全部 ΔdB | 剔除合成公路后 265 批 ΔdB | 时序 MAE | 改善 / 退步 / 持平 |
| --- | ---: | ---: | ---: | ---: |
| base | 0 | 0 | 16.36537 | — |
| rule | −0.00035 | −0.00029 | 16.35743 | 43 / 139 / 107 |
| ml | +0.02823 | +0.02131 | 16.30757 | 82 / 99 / 108 |
| tiny | +0.00048 | −0.00677 | 16.40260 | 107 / 66 / 116 |
| soft | +0.00115 | +0.00047 | 16.37153 | 124 / 97 / 68 |

| 场景 | ml ΔdB | ml 时序 MAE 变化 | tiny ΔdB | tiny 时序 MAE 变化 |
| --- | ---: | ---: | ---: | ---: |
| 体素地形 | −0.06338 | +0.04303 | +0.00309 | +0.01502 |
| 林地列车 | +0.04279 | −0.45777 | −0.01047 | +0.18492 |
| 公路 | +0.06913 | −0.31001 | +0.04333 | −0.03958 |
| 赛车追车 | −0.00076 | −0.01085 | +0.00233 | +0.00305 |

此前 45 窗口快测中，ml 在 T600 / AMD Radeon 核显分别提高 0.02125 / 0.02190 dB，两卡均为 11 个改善、21 个退步、13 个持平。bias 在 T600 上下降 0.00720 dB，34 个窗口退步，到此停止。dev10 的额外六窗口中，ml 两卡分别提高 0.02558 / 0.02605 dB，均为 4 个改善、1 个退步、1 个持平。

T600 的 45 个窗口中，ml 在 1/4、1/2、3/4 时刻分别变化 +0.04322、+0.02106、−0.00175 dB。公路在首张插帧收益较大，林地在最后一张仍有 +0.03958 dB。没有据此单独关闭某一时刻的模型，以保留反转输入的对称性。

## GPU 时间

[交替计时](../../../experiments/side11/bench.py)使用山路、林地、体素、山寺四对固定 1920×1080 RGBA8 输入。按轮次轮换运行顺序，各预热 6 次，保留 24 次。用 `fxInterpolate` GPU 时间戳相加光流与合成耗时，按每对场景分别取中位数。各组与同轮基线对照，表中为四个场景的相对耗时变化范围。计时不含输入上传、输出读回和呈现。未锁频，小幅波动不能视为稳定提速。

| 变体 | T600 2× | T600 4× | AMD 核显 2× | AMD 核显 4× |
| --- | ---: | ---: | ---: | ---: |
| rule | +1.8% 至 +2.4% | +6.0% 至 +6.4% | +2.7% 至 +4.7% | +7.2% 至 +12.0% |
| ml | +15.1% 至 +31.6% | +31.6% 至 +57.7% | +21.9% 至 +39.7% | +39.2% 至 +69.8% |
| tiny | +2.6% 至 +5.0% | +7.2% 至 +10.9% | +3.7% 至 +6.9% | +16.9% 至 +20.6% |
| bias | −0.5% 至 −0.3% | −0.1% 至 +0.1% | −0.2% 至 +0.6% | −0.1% 至 +0.7% |
| soft | −0.2% 至 −0.1% | −0.1% 至 +0.2% | −0.9% 至 +0.4% | −2.2% 至 −0.5% |

例如 4× 体素场景中，ml 使 T600 的每批中位耗时从 1.845 增至 2.910 ms，AMD 核显从 3.954 增至 6.714 ms。两卡的 2× 个别场景尾部波动较大，原始记录保留逐轮数据。未测试 D3D12、Vulkan 或宿主呈现，也未在核显跑完整 289 批。下一轮优先检查半分辨率网格上边界运动的传播，避免继续增加逐像素计算。

## 复测

Windows x64，使用已有 Python 依赖、VS C++ 工具和 Windows SDK。按 [dev7](../coverage/README.md) 构建读回工具，按 [dev10](../supervision/README.md) 生成 `side.npz`，或直接使用实验包中的两套权重。读回工具仅用于训练。以下示例假设权重在 `$work`，使用已有 `tiny.npz` 可跳过训练。适配器编号按本机调整。

~~~powershell
$work = Join-Path (Resolve-Path ..) '.test-tmp/frayxel-dev11'
$env:FRAYXEL_DLL = (Resolve-Path ../.test-tmp/frayxel-dev7/build/Release/frayxel_flow_probe.dll).Path
python -m experiments.side11.train $work --adapter 1
python -m experiments.side11.build $work base rule ml tiny bias soft
python -m experiments.side11.evaluate $work runs/v065/shots --adapter 1 --mode sequence --names base rule ml tiny soft
python -m experiments.side11.evaluate $work runs/v065/shots --adapter 1 --mode quick --by-phase --names base ml tiny
python -m experiments.side11.evaluate $work runs/v065/shots --adapter 1 --mode followup --names base rule ml bias
$env:FRAYXEL_SIDE11 = $work
$env:FRAYXEL_TEST_ADAPTER = '1'
python -m unittest tests.test_side11
~~~

计时程序每个输入文件为两张连续紧密排列的 1080p RGBA8 原始帧。将本地输入路径放入 `$pairs`，分别运行两组。快测、连续画面及计时素材不包含在实验包中。

~~~powershell
python -m experiments.side11.bench $work @pairs --adapter 1 --names base rule ml
python -m experiments.side11.bench $work @pairs --adapter 1 --names base tiny bias soft
~~~

[接口回归](../../../tests/test_side11.py)覆盖 433×237 合成输入、静止图、时间反转、RGB 与 RGBA 对照、标准版隔离和两档 2×/3×/4×。标准版在测试样本中逐字节一致，时间反转允许每通道 1 级舍入误差。
