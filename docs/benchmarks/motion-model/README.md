# v0.7.0-dev9 · 二维运动修正与可信度训练

**模型能修正部分运动，但还不能稳定改善游戏输出。** 继续使用 dev6 实时实现。新权重只用于离线评估。宿主仍提供两帧 RGB，无需新增深度、运动矢量、推理框架或 SDK 配置。

## 训练和比较方法

[合成器](../../../experiments/motion9/train.py)生成 320 组 384×224 的五帧序列，种子 9000–9319。每组包含平移背景、两个细前景和两个较宽前景，随机化位置、纹理、遮挡、横纵速度及亚像素偏移。任务只覆盖分层平移。游戏素材没有进入训练。

[两个小网络](../../../experiments/motion9/model.py)各含 291 个 FP32 参数，14 项输入、16 个 ReLU 单元，输出可信度与两个方向的位移修正。每对端点最多处理 384 个匹配，三个时刻共享预测。匹配在同一层、两轴误差各不超过 1 像素且中心在三个中间时刻和终点可见，才给正标签。用交叉熵训练可信度，正样本另计算位移残差平方损失。Adam 训练 1600 步，批大小 256，学习率从 0.005 降至 0.001。

| 候选来源 | 训练候选 / 正样本 | 主要区别 |
| --- | ---: | --- |
| 独立角点 | 62,356 / 52,898 | 两端各取最多 384 个变化区域角点，用 3×3 稀疏 RGB 描述子做双向最近邻匹配，比较次近距离。 |
| SDK 网格 | 91,053 / 54,511 | 两档交替提供运动网格。按中心颜色变化选块，使用反向运动检查往返一致性。两档共用同一套网格权重。 |

[评测工具](../../../experiments/motion9/evaluate.py)比较 dev6 基线、固定规则、仅可信度筛选和筛选后修正。模型阈值为 0.95，每轴修正限制在 ±1 像素。轨迹周围取 5×5 像素，按各时刻反向采样两帧。颜色分歧超过 24、越界或多个候选冲突时保留基线。中间帧和图层标签仅用于训练监督与离线评分。

## 合成与回归结果

NVIDIA T600 Laptop GPU，D3D11 内置着色器，4×，FP16 亮度。训练之外另取 48 组斜向前景（种子 15000–15047）、[dev8](../projection/README.md) 的 32 组斜向序列，以及 15 段回归镜头中的 45 个窗口，含合成公路。三列 ΔdB 均按各自样本的全图 RGB 平方误差汇总计算，正值更好。胜负按每个窗口三个输出时刻的误差之和划分。

| 模型和档位 | 新斜向 ΔdB | dev8 斜向 ΔdB | 回归 ΔdB | 回归改善 / 退步 / 持平 | 回归运动边缘时序 MAE，越低越好 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 独立角点 · 标准 | +0.34186 | +0.04391 | −0.03917 | 12 / 31 / 2 | 15.98535 → 16.02612 |
| 独立角点 · 性能 | +0.33542 | +0.04370 | −0.03790 | 12 / 31 / 2 | 16.60579 → 16.64255 |
| SDK 网格 · 标准 | +0.00056 | +0.00139 | −0.00626 | 25 / 19 / 1 | 15.98535 → 15.98681 |
| SDK 网格 · 性能 | +0.00095 | +0.00249 | −0.00429 | 18 / 25 / 2 | 16.60579 → 16.60520 |

在新斜向集上，标准版独立角点的固定规则、仅可信度和完整修正分别提高 0.25836、0.31957、0.34186 dB。完整修正改善 47/48 组。只统计同一批通过筛选且真值正确的正样本，平均位移端点误差从 0.2636 降至 0.0985 像素。该值不包含漏检和误匹配，不能代表所有前景的运动精度。

标准版网格模型在新斜向集上的对应误差从 0.2436 降至 0.1207 像素，最终画质变化却很小。在回归集中，同一批网格候选只用固定规则时为 +0.00054 dB，仅用模型筛选为 −0.00630 dB。加上位移修正后，林地和平台跳跃的改善抵不过公路的回退。训练标签能描述几何对应关系，却没有衡量覆盖原像素是否值得。下一轮优先验证直接监督三个时刻的重建收益，增加透视和遮挡变化。

## 计算成本和接入边界

45 个回归窗口中，标准版在 CPU 上各步骤的中位耗时如下。匹配含特征提取，投射含复制输出。各项分别取中位数。计时不含基线插帧、GPU 读回或评分。测试窗口分辨率不一，不据此估计实时帧率。

| 方法 | 匹配与特征 ms | 网络 ms | 三帧投射 ms |
| --- | ---: | ---: | ---: |
| 独立角点 | 16.443 | 0.051 | 2.224 |
| SDK 网格 | 2.269 | 0.064 | 1.790 |

模型推理在 CPU 完成。AMD Radeon 核显只做角点标准版、网格性能版的合成小样复核，未重新评测 D3D12、Vulkan 或游戏呈现。两种 NPZ 权重有不同的输入定义，不能替换 SDK 的 `motion.json`。

## 复现

使用仓库已有 Python 依赖与 [dev7 诊断 DLL](../coverage/README.md)。在仓库根目录执行，适配器编号依本机调整。没有本地回归素材时省略 `--shots runs/v065/shots`。

~~~powershell
$work = Join-Path (Resolve-Path ..) '.test-tmp/frayxel-dev9'
cmake -S . -B "$work/build" -A x64 -DBUILD_TESTING=ON
cmake --build "$work/build" --config Release --target frayxel_flow_probe --parallel 4
$env:FRAYXEL_DLL = "$work/build/Release/frayxel_flow_probe.dll"
$env:OPENBLAS_NUM_THREADS = '1'
python -m experiments.motion9.train "$work/points.npz"
python -m experiments.motion9.train "$work/grid.npz" --grid --adapter 1
python -m experiments.motion9.evaluate "$work/points.npz" "$work/standard.csv" --adapter 1 --shots runs/v065/shots
python -m experiments.motion9.evaluate "$work/points.npz" "$work/performance.csv" --adapter 1 --shots runs/v065/shots --performance
python -m experiments.motion9.evaluate "$work/grid.npz" "$work/grid-standard.csv" --adapter 1 --shots runs/v065/shots --grid
python -m experiments.motion9.evaluate "$work/grid.npz" "$work/grid-performance.csv" --adapter 1 --shots runs/v065/shots --grid --performance
$env:FRAYXEL_FLOW_PROBE = $env:FRAYXEL_DLL
$env:FRAYXEL_TEST_ADAPTER = '1'
python -m unittest tests.test_motion9 tests.test_coverage tests.test_batch_sequence
~~~

每份 CSV 包含 125 个窗口 × 4 种方法。角点版在本机重复训练得到相同参数。网格版使用本机 GPU 的运动输出，不同设备可能有差异。
