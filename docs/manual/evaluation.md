# 候选着色器与合成回归

[返回手册](../reference.md) · [接入指南](../integration.md)

### 独立测试候选着色器

在[交替测速](../benchmarks/v0.5/BENCHMARK-v0.5-dev2.md#复测)命令上增加 --candidate-shader 可直接比较两份 HLSL。省略时使用项目内的 midpoint.hlsl。--candidate 单独指定候选模型，默认使用 motion.json。以下示例使用同一套默认权重，pairs 下每组含 1920×1080 的 a.png 和 b.png。

同档比较时，亮度精度需要在两侧分别指定。全 8 位使用 `--baseline-luma8 --candidate-luma8`，混合精度使用 `--baseline-luma-mixed --candidate-luma-mixed`。省略对应一侧的精度参数时，该侧使用半精度亮度。

~~~powershell
$work = "../.test-tmp"
python -m frayxel.benchmark "$work/pairs" --baseline-shader frayxel/midpoint.hlsl --baseline frayxel/motion.json --candidate-shader "$work/candidate.hlsl" --csv "$work/ab.csv"
~~~

### 评估纯光流融合的收益上限

使用第 42 轮或更新的 Release DLL，每组输入包含 a.png、mid.png 和 b.png。在 D3D11 上以八候选全 8 位读取纯光流候选，并核对复算颜色和实际输出。真实中点只用于离线评估。

~~~powershell
python -m frayxel.flow_oracle ../.test-tmp/triplets ../.test-tmp/flow-bounds.csv --samples 24576 --seed 43
~~~

CSV 分整帧与运动边缘，分别列出仅改变方向权重、仅改变原图均值占比、同时改变三种颜色权重时能消除的平方误差比例。三者共享同一个基准，不能相加。无误差时百分比留空。计算方法和限制见[第 43 轮报告](../benchmarks/v0.5/BENCHMARK-v0.5-dev43.md)。

### 评估局部运动修正

使用与上节相同的三帧目录和 Release DLL。以下命令抽取完整 4×4 区块，逐步扩展对称采样范围，比较逐像素、2×2 和 4×4 共享选择的误差下限。

~~~powershell
python -m frayxel.shift_oracle ../.test-tmp/triplets ../.test-tmp/shift.csv --blocks 1024 --seed 4500
~~~

加上 `--candidate-shader 路径/shift2.hlsl` 可同时比较实验着色器与纯光流在整帧找回和丢失的边缘像素。该参数可省略。各半径行共享相同的整帧计数，不能累加。半径 1 的行另列出双路失配处在五种位置上的颜色覆盖情况。字段解释和局限见[第 45 轮报告](../benchmarks/v0.5/BENCHMARK-v0.5-dev45.md#复测)。

### 复测邻域运动能覆盖多少失配

沿用上一节的三帧目录和常规 Release DLL。使用相同的样本顺序、种子和区块数，工具会复原上一节五个采样位置都找不到接近颜色的像素，再分别检查只用中心、增加 8 像素邻域和再增加 16 像素邻域的结果。

~~~powershell
python -m frayxel.grid_oracle ../.test-tmp/triplets ../.test-tmp/grid.csv --blocks 1024 --seed 4500
~~~

CSV 中的 `covered_pct` 表示上述固定失配像素中至少有一个可用颜色的比例。`paired_saved_pct` 和 `any_saved_pct` 允许离线查看真实中点，按块选择端点均值或再允许单侧颜色。后两列是全部抽样点的平方误差收益上限。实验版需要配套 DLL，详见[第 46 轮报告](../benchmarks/v0.5/BENCHMARK-v0.5-dev46.md)。

### 复测第 44 轮轻量 AI

准备有训练许可的 `games`、`maze`、`maze120`、`synthetic` 四个分区，每个样本目录下放 a.png、mid.png 和 b.png。用独立的新目录接收权重和着色器。下例的计时输入为 48 对 1080p 图片，每对各有 a.png 和 b.png。

~~~powershell
$env:FRAYXEL_DLL = (Resolve-Path build/Release/frayxel_gpu.dll).Path
$work = "../.test-tmp"
python -m frayxel.fallback "$work/mix" "$work/ai44"
python -m frayxel.benchmark "$work/pairs" --baseline-shader frayxel/midpoint.hlsl --candidate-shader "$work/ai44/fallback.hlsl" --baseline frayxel/motion.json --baseline-luma8 --candidate-luma8 --csv "$work/ai44/perf.csv"
~~~

网络参数已写入实验着色器的 `FX_FLOW_ONLY` 分支。看计时表的 `flow` 行，`ai` 行仍走原有模型。超过内置性能预算时工具会在写完 CSV 后以状态码 1 退出。连续画质复测见[第 44 轮报告](../benchmarks/v0.5/BENCHMARK-v0.5-dev44.md#复测)。

### 评估按块选择两种模式的收益上限

[第三十六轮实验](../benchmarks/v0.5/BENCHMARK-v0.5-dev36.md)使用同一份 motion.json，分别运行默认和性能着色器。先构建 Release，确保 DLL 旁的 midpoint-performance.hlsl 和当前源码来自同一次构建。输入目录按镜头和帧号组织，每组包含 a.png、mid.png 和 b.png。

~~~powershell
python -m frayxel.block_oracle ../.test-tmp/triplets ../.test-tmp/blocks.csv
~~~

工具按 4×4 区块比较两种输出对真实中点的 RGB 平方误差和。每帧按收益降序选取最多 1%、5%、10% 的块，向上取整，只计切换到默认模式后误差下降的块。CSV 按镜头及整体汇总。default_win_pct 和 fast_win_pct 以全部块为分母，剩余为平局。saved_pct 表示自由选块能消除的性能模式误差占比，top5_share_pct 表示 5% 预算能拿到的收益占全部可消除误差的比例。分母为零时留空。真值只参与离线评分，实际运行时无法照此选块。

### 快速生成类 3D 公路回归镜头

无需下载素材。以下命令生成高速转弯、前车变道和密集护栏三个镜头，每段 16 组三帧。画面按 60 Hz 仿真步长分别渲染，参考帧与两端输入共享场景和时间轴。第二条命令需要构建 Release，比较纯光流、默认 AI 与自己的候选模型。修改输出路径以重复生成，已有目录不会被覆盖。

~~~powershell
python -m frayxel.road ../.test-tmp/road-check --width 1280 --count 16 --seed 927
python -m frayxel.sequences compare ../.test-tmp/road-check --candidate ../.test-tmp/trained/model.json --csv ../.test-tmp/road-check.csv
~~~

宽度支持 320 到 1920 的 16 倍数，固定 16∶9。每段支持 1 至 32 组。不同种子仍属于同一种自绘场景，仅用作开发回归，不能替代独立游戏验收。

### 检查重复立柱的光流错配

需要 D3D11 Release DLL。以下命令分别评测原始立柱与明暗交替的立柱。默认渲染 16 个相同的中间时刻，比较 30、60、120 FPS 输入。可用 `--count 3 --width 960` 快速预检。输出目录内的临时着色器在测试结束时清理。

~~~powershell
python -m frayxel.posts ../.test-tmp/uniform.csv
python -m frayxel.posts ../.test-tmp/alternating.csv --alternate
~~~

按真实投影位移是否达到 24 像素分组。CSV 分别记录同柱、相邻柱、其他柱、未命中立柱的像素数及平均端点距离。明暗交替只用于诊断。详见[第三十轮](../benchmarks/v0.5/BENCHMARK-v0.5-dev30.md)。

要检查正确运动有没有进入精细搜索，运行 `python -m frayxel.post_trials ../.test-tmp/coverage.csv`。工具统计实际选中位移、局部候选、完整候选和补齐四角后的同柱命中数与端点距离不超过 3 像素的数量。各列除以同一行的 pixels 得到比例。这里只看网格原始位移，详见[第三十一轮](../benchmarks/v0.5/BENCHMARK-v0.5-dev31.md)。
