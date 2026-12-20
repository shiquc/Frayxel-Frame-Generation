# 细小前景的位移与合成

**保留 v0.7.1。** D3D11 标准版上，借用远处的运动向量可提高合成窄条的网格命中率，但对高速细条的实际还原帮助很小。手指内部和实录多余边缘都有退步。离线投射依赖近乎完全一致的纹理，游戏实录中命中太少。两种着色器只在临时副本中编译，均不进入 SDK。

## 分层诊断

使用[原有测试场景](../coverage/diagnose.py)，640×360，4×，首尾横移 16、48、96 像素，背景静止或向左 16 像素。两端按所属网格计数，双向位移换算到原图后，欧氏误差不超过 2 像素为命中。固定起点的 24 组基线中，120 像素宽的前景从最粗层到最细层分别命中 48.47%、45.54%、54.55%、60.25%、62.16%。8 像素细条五层均为 0%。该指标只统计网格保留的向量，无法区分未搜索和落选。

额外改变横向起点 0 至 7 像素、增加 8 像素纵移，或令细条与宽前景反向移动。每种变化 48 组，共 168 组。反向组包含细条与背景同速的简单情况。按首尾位移统计各组的网格命中和三张生成帧的细条区域 RGB 平均绝对误差（MAE，越小越好）。

| 横移量 | 基线命中 | span 命中 | 基线 MAE | span MAE |
| --- | ---: | ---: | ---: | ---: |
| 16 px | 14.29% | 52.31% | 38.741 | 37.012 |
| 48 px | 0% | 26.81% | 46.974 | 46.974 |
| 96 px | 0% | 0% | 47.111 | 47.111 |
| 汇总 | 4.76% | 26.37% | 44.275 | 43.699 |

[实验着色器](carry.hlsl)在最细层对匹配较差且中心亮度不符的块，沿坐标轴借用上一级向量，用中心和四个内点复核。carry 试 16、64 像素距离，span 试 32、192 像素。两者不增加调度或缓存，采样有额外开销。span 的长距离恰好能触及部分同向宽前景，因此特别检查了反向运动，后者未见改善。

反向取样从输出位置出发。48 像素组约 34% 的目标细条像素在两个方向的四个相邻网格上都没有运动，取样无法到达端点的细条。span 相对基线在这组有 99.98% 的细条像素颜色完全相同。命中源位置的位移不能保证中间位置的像素用得上。

## D3D11 快测

画质在 T600 Laptop GPU 上测试。实录沿用 [22 组横移和转镜窗口](../occlusion/evaluate.py)，覆盖 1080p 和部分 1440p 的 3×、4×。边缘采用 2 像素匹配容差。手指为 18 组简化的刚性轮廓。下表为相对 v0.7.1 的变化，正数为误差增加。

| 方案 | 手指内部 MAE | 实录平方误差 | 多余边缘 | 遗漏边缘 | 运动边缘时序误差 |
| --- | ---: | ---: | ---: | ---: | ---: |
| carry | +9.85% | −0.086% | +1.784% | −0.368% | −0.030% |
| span | +10.00% | −0.126% | +3.333% | −0.747% | −0.015% |

22 组叠加测试的绿色准星共 1100 个笔画像素均未改变。黄色字形超阈值比例从 20.40% 变为 20.53% 和 20.50%。1080p 下三组固定输入，2× 至 4×，各预热 8 轮、轮换 24 轮，每版 216 个 GPU 时间样本。光流加合成耗时中位数在 T600 分别增加 1.13% 和 1.13%，AMD Radeon Graphics 分别变化 −1.72% 和 −1.58%，单轮负值不作为提速结论。

## 离线投射对照

复用[双向投射](../coverage/compare.py)，从 span 与基线不同的块中提取 2×2 匹配，投射到原版结果上。未经筛选时，背景在两个端点都可见，在中间帧却可能被手指遮住，手指内部 MAE 增加 40.12%。增加多数背景检查后，若超过半数网格具有相同的取整位移，剔除与其最大分量差小于 4 像素的候选，手指内部 MAE 变化 −0.04%。

筛选后，错位起点和斜向组的细条 MAE 分别下降 36.21% 和 31.73%，反向组未改善。11 组 4× 游戏实录的 33 个中间帧合计仅改变 36 个像素，其中 17 个更接近参考、19 个更差。这里使用两次光流、读回和 CPU 对照，仅用于定位问题，不计入上表实时开销。

## 复现

在 v0.7.1 仓库根目录，使用开启 BUILD_TESTING 和 FRAYXEL_AUTO_PAN 的 Windows x64 Release 构建。下列命令假设已配置实验目录，适配器 1 为 T600，0 为 AMD。素材路径与前几轮一致，原始游戏录像不随代码分发。

~~~powershell
$clips = (Resolve-Path '..\.test-tmp').Path
$work = Join-Path $clips 'frayxel-thin'
$build = Join-Path $clips 'frayxel-071\build'
New-Item -ItemType Directory -Force $work
cmake --build $build --config Release --target frayxel_flow_probe
Copy-Item "$build\Release\frayxel_flow_probe.dll" "$work\base.dll"
python -m experiments.thin.build $work carry
python -m experiments.thin.build $work span
python -m experiments.thin.evaluate $work $clips
python -m experiments.thin.projection $work $clips
python -m experiments.thin.projection $work $clips --guarded
python -m experiments.occlusion.report "$work\clips-1.csv"
python -m experiments.occlusion.time_gpu $work $clips --adapter 1 --names carry span --rounds 24
python -m unittest tests.test_thin
~~~

[逐层命中](results/grid-1.csv) · [输出像素](results/output-1.csv) · [游戏实录](results/clips-1.csv) · [手指与间隙](results/detail-1.csv) · [筛选前](results/projection-1.csv) · [筛选后](results/guarded-1.csv)
