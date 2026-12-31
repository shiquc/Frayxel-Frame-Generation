# Frayxel v0.9.1 微型AI 核心代码

这里单独保留标准 SDR 插帧中的颜色恢复算法。训练只需 Python 和 NumPy。推理将权重写入 HLSL，输入来自两端画面和合成器已有的运动信息。正式程序未接入这个实验。

- [microai.py](microai.py) 实现候选筛选、特征构造、蒸馏、Adam 拟合、推理和权重导出。标准化已折入第一层。
- [restore.hlsli](restore.hlsli) 保留运动限幅和颜色混合。导出时自动绑定对应打分函数。
- [verify.py](verify.py) 包含快速自检和本地样本复现。批量测评、图表和录屏采集流程留在[训练归档](../student091/)及[跨游戏归档](../transfer091/)。

| 方案 | 参数 | 默认步数 | 用途 |
| --- | ---: | ---: | --- |
| 520 | 17 | 3,600 | 16 输入线性教师 |
| 30002 | 9 | 3,600 | 中心颜色打分 |
| 30006 | 9 | 3,600 | 已有合成颜色打分 |
| 31012 | 13 | 3,600 | 12 输入线性打分，运动限幅 |
| 32013 | 57 | 6,400 | 12 输入、4 个 ReLU 隐藏单元和 1 个输出，运动限幅 |

**优先参照 31012。** 32013 在真实中点略好，另外 15 款游戏的 4× 和 6× 汇总误差略高。两者都只计算恢复原色的权重，无法直接修正运动错配。详见[双卡实测](../transfer091/README.md)。

## 运行

在仓库根目录执行。快速自检不需要显卡、存档或录像。使用自备连续真帧训练和预览，按[录屏训练说明](../student091/#用自己的录像)运行现有入口。

~~~powershell
$code = 'experiments/microai091'
python -B "$code/verify.py"
# 已有实验拟合缓存时，重新导出 32013。请使用新的输出目录。
python -B "$code/microai.py" 32013 --weights ../.test-tmp/frayxel-transfer091/weights/head-32007.json --out build/microai091/network
# 已有采样表和两个教师时，重新拟合 31012。去掉 --teachers 可以直接使用真帧监督。
python -B "$code/microai.py" 31012 --samples signals.npy --teachers synthetic.json real.json --out build/microai091/linear
~~~

输出为 `weights.json` 和 `score.hlsli`。31012、32013 分别使用训练编号 31006、32007 的权重，导出时附带 `frayxelRestore`。在原合成器得到 `rgb` 后调用一次，替换实验中的颜色恢复分支。两端点直接混合的颜色为 `raw`，相位权重为 `PHASE`。每次只包含一种导出实现。

~~~hlsl
float4 motion = float4(a.f1.y, min(residual.x, residual.y),
                       max(residual.x, residual.y), saturate(miss));
rgb = frayxelRestore(rgb, raw, PHASE, a.f1.z, motion);
~~~

520、30002、30006 仅导出打分函数，仍需按原方案构造输入。两个 9 参数方案的权重形状相同，特征不同，加载时须指定正确的编号。

## 样本和复现

`--samples` 使用按行拼接的 float32 候选记录。520、30002、30006 使用 28 列的 glyph 采样表，31012、32013 使用 32 列的 signals 采样表。采集时已筛选彩色候选。前 16 列为教师特征，16–18、20–22、24–26 分别是当前合成色、原色和真帧 RGB，27 为标签，28–31 为额外运动特征，列号从零开始。19、23 为颜色记录的第四分量，采集时用第 19 列大于零筛选有效行。蒸馏时先按真帧计算风险权重，再将 25% 真值和 75% 双教师平均预测作为训练目标。

已有本机的短间隔采样缓存和程序化教师时，可执行以下命令。它按原顺序读取 282 组样本，重新拟合实录教师和四个学生，并对照归档中权重 JSON 和 HLSL 打分函数的 SHA-256。逐字节复现使用原实验的 Python 3.12.10、NumPy 2.2.6，其他浮点环境可能产生差异。录像、样本和权重均未提交。

~~~powershell
python -B experiments/microai091/verify.py --cache ../.test-tmp
~~~
