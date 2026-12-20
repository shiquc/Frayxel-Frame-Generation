# v0.7.0-dev18 · 快速横移的宽搜索保护

[评测数据](results/) · [实验代码](../../../experiments/flow18/) · [方案取舍与后续计划](../../../ROADMAP.md#快速转镜实验的取舍)

**保留 dev13 默认设置。** D3D11 测试版在 [dev17](../fast-search/README.md) 的基础上过滤孤立的远距离匹配。它减轻了部分最差结果，也放弃了一些有效的运动。现有材料不足以支持默认开启或替换旧版宽搜索。

## 实现与限制

Spider-Man 第 32 帧起点的 1080p 2× 是 dev17 退步最大的窗口。只有 8 个粗网格位置发生变化。尝试利用同一线程组的方向信息，限制孤立的错误位移向后续层传播。

- [构建脚本](../../../experiments/flow18/build.py)在临时副本里保留局部搜索结果。只有内置宽搜索、自动转场和双向粗搜索同时启用时，才加入[方向统计](../../../experiments/flow18/vote.hlsl)。
- 每个 4×4 线程组最多 32 票。横向位移绝对值至少 5 个粗层像素才计票，反向向量先翻转符号。仅保留票数领先且达到门槛的远候选，其余方向还原各自的局部结果。vote 至少 5 票，strict 至少 10 票。
- 每组共享一个 32 位计数器，增加两次组内同步。没有新增全屏计算、GPU 回读或历史状态。边界外线程也参与同步。平票偏向正方向，边缘残组因有效样本少更容易回退，组内反向运动和小前景仍有风险。
- 只在创建 D3D11 流时启用 `FXRT_WIDE_MOTION` 才使用候选。V1 接口、正式 SDK、D3D12、Vulkan 和宿主不变。未增加异步诊断接口。

## 游戏实录

T600 Laptop，D3D11 标准档。以 dev13 关闭宽搜索为基线。每批输入两张相隔 2、3 或 4 帧的原图，比较所有中间帧与实录真值的 RGB 平方误差总和。ΔPSNR 按累计平方误差计算，高分辨率和高倍率占比更大。时序误差按[真实运动边缘处的帧间残差差分](../../../frayxel/batch_sequence.py)统计，负值表示改善。

[取样列表](../../../experiments/flow18/evaluate.py)沿用 dev17 的 12 个起点、60 批，另取 20 个起点、96 批。新增部分包括前三段录制中不重叠的窗口和另外四段录制。高度按 16∶9 裁取，只在宽度足够时测 1440p。同一起点复用多个倍率及分辨率，156 批共 312 张生成帧，样本之间有相关性。

| 实录 | 方法 | 改善 / 退步 / 持平 | ΔPSNR (dB) | 时序误差 |
| --- | --- | ---: | ---: | ---: |
| 原 60 批 | dev13 宽搜索 | 27 / 3 / 30 | +0.8061 | −2.346% |
| | dev17 relative | 30 / 8 / 22 | +0.8700 | −2.961% |
| | dev18 vote | 23 / 3 / 34 | +0.8580 | −2.939% |
| | dev18 strict | 19 / 1 / 40 | +0.8118 | −2.712% |
| 新增 96 批 | dev13 宽搜索 | 26 / 3 / 67 | +0.5640 | −0.573% |
| | dev17 relative | 32 / 10 / 54 | +0.6023 | −0.708% |
| | dev18 vote | 13 / 0 / 83 | +0.5634 | −0.609% |
| | dev18 strict | 11 / 0 / 85 | +0.5250 | −0.533% |

原先退步的 8 批，vote 有 6 批恢复到与默认输出相同，包括原来下降 0.172 dB 的窗口。God of War 第 68 帧起点的 1080p 3× 和 Spider-Man 第 200 帧起点的 1440p 2× 仍退步，分别下降 0.036 和 0.017 dB。后者的 1080p 4× 新增一次退步，下降 0.009 dB。

新增 96 批里，vote 的 13 批改善全部来自 Spider-Man，另外六段录制均与默认输出相同。直接比较 dev13 已有宽搜索，vote 在原 60 批中 22 批更好、11 批更差，新增 96 批中 12 批更好、17 批更差。再取 15 段现有素材各首个完整窗口共 45 批，vote 和旧版宽搜索的时序误差分别下降 0.545% 和 0.711%。停止继续提高门槛。

### vote 的运动连续性

进入、内部和退出分别指原帧到首张生成帧、相邻生成帧、末张生成帧到下一张原帧的时序误差变化。多余轮廓统计与真值边缘相距超过两像素的预测边缘，仅作重影的间接指标。

| 实录 | 尺寸与倍率 | 进入 | 内部 | 退出 | 多余轮廓 |
| --- | --- | ---: | ---: | ---: | ---: |
| 原 | 1080p 3× | −0.57% | −0.32% | −0.52% | −3.50% |
| 原 | 1080p 4× | −7.47% | −3.32% | −4.67% | −10.95% |
| 原 | 1440p 3× | −4.37% | −1.72% | −3.20% | −16.01% |
| 原 | 1440p 4× | −8.34% | −2.59% | −5.10% | −10.46% |
| 新增 | 1080p 3× | −0.37% | −0.32% | −0.19% | −7.31% |
| 新增 | 1080p 4× | −1.30% | −0.92% | −1.10% | −1.83% |
| 新增 | 1440p 3× | −0.74% | −0.81% | −0.58% | −7.69% |
| 新增 | 1440p 4× | −0.66% | −0.43% | −0.77% | +2.16% |

1080p 2× 原 12 批中只有 1 批改善，合计 +0.0104 dB，新增 20 批全部持平。156 批中未发现相邻输出逐像素相同或触发硬切。局部停顿、转镜形变和实际呈现间隔仍需单独验证。

## GPU 时间

运行版 DLL，D3D11 标准档。每批 GPU 光流加合成时间，单位 ms，表中为中位数 / P95。沿用 dev17 的三个计时窗口，其中两个可测 1440p。各预热 8 轮，交替执行。T600 复测 32 轮，AMD 16 轮。未含宿主调度和显示延迟。

| 尺寸与倍率 | T600 dev13 默认 | T600 vote | Radeon 核显 dev13 默认 | Radeon 核显 vote |
| --- | ---: | ---: | ---: | ---: |
| 1080p 2× | 2.027 / 2.172 | 2.038 / 2.176 | 4.631 / 4.980 | 4.773 / 5.102 |
| 1080p 3× | 2.565 / 2.732 | 2.585 / 2.693 | 5.729 / 6.216 | 5.905 / 6.399 |
| 1080p 4× | 3.469 / 3.574 | 3.315 / 3.380 | 7.927 / 8.464 | 7.640 / 8.004 |
| 1440p 2× | 3.638 / 3.745 | 3.618 / 3.686 | 8.463 / 9.127 | 8.089 / 8.520 |
| 1440p 3× | 5.022 / 5.378 | 4.717 / 4.857 | 12.150 / 14.412 | 10.487 / 11.538 |
| 1440p 4× | 6.881 / 7.161 | 6.263 / 6.385 | 18.215 / 19.025 | 15.068 / 17.042 |

T600 首轮 16 轮的 1080p 2× P95 从 2.215 升到 2.534 ms，改变测试顺序并复测后没有重现。T600 复测时 vote 相对 dev17 六档中位数变化均在 ±0.016 ms 内。核显 1080p 2× 和 3× 中位数比默认高约 3%。这些数值受具体镜头和运动估计结果影响，无法推断通用加速比。

两版分别通过 5 项原生测试。两张卡上另测标准档和性能档，1080p 合成纹理左右平移 336 像素，2×、3×、4× 每张中间帧的中心模板位置误差不超过 1 像素，相关峰值高于 0.9。静帧、奇数尺寸、硬切、关闭后恢复默认输出均通过。

## 复现

安装 NumPy 后，在项目根目录可以直接复核画质和耗时。原 60 批与新增 96 批分别汇总，同一帧对只保留一份已核对一致的默认版结果。计时文件中适配器 1 为 T600，0 为 Radeon 核显。

```powershell
python -m experiments.flow18.report docs/benchmarks/direction-vote/results/review60.csv
python -m experiments.flow18.report docs/benchmarks/direction-vote/results/additional96.csv
python -m experiments.flow18.report docs/benchmarks/direction-vote/results/timing-1-base-vote-relative.csv --timing
python -m experiments.flow18.report docs/benchmarks/direction-vote/results/timing-0-base-relative-vote-strict.csv --timing
```

重新生成画面需要本地原片和 D3D11 环境，原片未分发。画质统计使用探针 DLL，计时使用运行版。适配器序号根据本机调整。

```powershell
$clips = '..\.test-tmp'
$out = Join-Path $clips frayxel-dev18-repro
python -m experiments.flow15.build $out base --runtime
python -m experiments.flow17.build $out --names relative --runtime
python -m experiments.flow18.build $out --names vote strict --runtime
Copy-Item "$out/base.dll" "$out/wide.dll"
Copy-Item "$out/base.hlsl" "$out/wide.hlsl"
foreach ($set in 'original','additional') {
    python -m experiments.flow18.evaluate $out --clips $clips --set $set --names base wide relative vote strict
    python -m experiments.flow18.report "$out/$set-1-base-wide-relative-vote-strict.csv"
}
python -m experiments.flow17.evaluate $out --shots runs/v065/shots --names base wide relative vote
$rt = Join-Path $out runtime
foreach ($name in 'base','relative','vote','strict') {
    Copy-Item "$rt/$name/frayxel_gpu.dll" "$rt/$name.dll"
    Copy-Item "$out/$name.hlsl" "$rt/$name.hlsl"
}
$env:FRAYXEL_FLOW18 = (Resolve-Path $rt).Path
foreach ($adapter in 1,0) {
    $env:FRAYXEL_TEST_ADAPTER = $adapter
    python -m unittest tests.test_flow18
    python -m experiments.flow17.evaluate $rt --clips $clips --rounds 16 --adapter $adapter --names base relative vote strict
}
python -m experiments.flow17.evaluate $rt --clips $clips --rounds 32 --adapter 1 --names base vote relative
python -m experiments.flow18.report "$rt/timing-1-base-vote-relative.csv" --timing
```
