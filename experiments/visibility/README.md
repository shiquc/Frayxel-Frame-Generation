# 遮挡边缘取色实验

[v0.7.2](../../docs/benchmarks/BENCHMARK-v0.7.2.md) 已在三个后端的标准版采用 `guard`。以下保留 v0.7.1 上的 D3D11 实验记录。四个变体只修改临时副本的全分辨率纯光流合成，复用已有采样，不增加纹理读取、历史帧或调度。未改动运动估计、AI、性能版或接口。没有验证 D3D12、Vulkan、HDR 和宿主呈现。

## 取舍

两条轨迹得到的颜色不一致时，原版会根据两端的颜色差，用更可信的一侧修正另一侧。`fit` 再检查提供颜色的轨迹与目标像素相差多远。偏差在 1 像素以内时保持原权重，超过后逐渐降低，达到 4 像素时保留原权重的 25%。

另试了两种方法。`leak` 在修正后减小原轨迹重新参与混色的权重。`relative` 只在原轨迹比提供颜色的轨迹更接近目标至少 1 像素时减弱修正，跳过源位置越界的情况。

以下为 [22 组筛选](results/sample-1-leak-fit.csv)和[相对偏差对照](results/sample-1-relative.csv)，T600 Laptop GPU，3× 和 4×。各列为误差总量相对默认版的变化，负值表示误差下降。

| 方法 | RGB 平方误差 | 多余轮廓 | 遗漏轮廓 | 运动边缘时序误差 |
| --- | ---: | ---: | ---: | ---: |
| leak | +0.173% | +1.831% | −0.573% | +0.064% |
| fit | −0.642% | −11.320% | +2.759% | −0.331% |
| relative | −0.032% | −3.248% | +0.992% | −0.089% |

## 扩大回归

[7 段实录，156 组](results/full-1-fit.csv)，含筛选窗口。每个倍率 32 组 1080p、20 组 1440p，含同源不同分辨率。多余轮廓为参考帧附近找不到对应边缘的输出像素，遗漏反向统计，采用 Canny 60/140 与 5×5 容差。时序误差统计运动边缘相邻帧 RGB 有符号误差变化，含原帧衔接。轮廓计数无法直接换算成主观重影或流畅度。

| fit | RGB 平方误差 | 多余轮廓 | 遗漏轮廓 | 时序误差 |
| --- | ---: | ---: | ---: | ---: |
| 2× | −0.653% | −6.130% | +0.738% | −0.121% |
| 3× | −0.373% | −6.759% | +0.996% | −0.144% |
| 4× | −0.430% | −8.944% | +1.388% | −0.189% |
| 合计 | −0.432% | −8.038% | +1.182% | −0.165% |

135 组整帧平方误差下降，132 组多余轮廓减少，138 组遗漏增加。Spider-Man 多余轮廓下降 12.22%，足球片段反而增加 0.55%。不能据此认为遮挡已解决。

- [3× 轮廓两侧](results/edges-1-leak-fit.csv)测 80°、90°、100° 视场角、±6° 转动和同向匀速前景。1080p 取边缘两侧各 3 像素，1440p 各 4 像素。fit 内侧 RGB 平均绝对误差增加 1.70%，外侧增加 0.06%。《战神》第 68 帧附近头部、手部、肩部固定窗口分别变化 +0.60%、+0.49%、−0.45%，窗口包含邻近背景。
- [4× 合成平移](results/layers-1-leak-fit.csv)中只在 A 或 B 可见的背景误差增加 0.12%、0.15%。[模拟手指和指间空隙](results/detail-1-leak-fit.csv)分别增加 0.37%、0.89%。继续加大修正可能进一步损失细节。
- [实录上叠加绿色准星和字幕](results/hud-1-leak-fit.csv)，1100 个准星笔画像素保持一致。单独测固定彩色笔画时，[AMD](results/strokes-0.csv) 的 2× 和 4× 正中帧各有 4/528 个原先就存在误差的青色像素进一步变差，单通道最大变化 39/255。3× 及 [T600](results/strokes-1.csv) 的 fit 笔画未改变。这是已知问题，暂不启用为默认方案。

## GPU 耗时

D3D11 标准版，实录固定帧对，8 轮预热、24 轮交替计时。1080p 三组，1440p 两组。每对输入整批的光流与合成 GPU 时间之和，表中为合并中位数，单位毫秒，未计采集和呈现。

| 默认 → fit | 2× | 3× | 4× |
| --- | ---: | ---: | ---: |
| [T600](results/timing-1-base-leak-fit.csv) 1080p | 2.090 → 2.093 | 2.673 → 2.680 | 3.446 → 3.453 |
| T600 1440p | 3.697 → 3.709 | 4.844 → 4.859 | 6.502 → 6.535 |
| [Radeon](results/timing-0-base-leak-fit.csv) 1080p | 4.678 → 4.680 | 5.805 → 5.787 | 7.459 → 7.469 |
| Radeon 1440p | 8.158 → 8.325 | 10.343 → 10.319 | 14.769 → 14.724 |

Radeon 1440p 2× 首轮增加 2.06%。[单独复测 48 轮](results/timing-0-repeat-1440.csv)中位数 8.074 → 8.175，增加 1.26%，P95 为 8.644 → 8.653。小幅正负变化可能受时钟和负载波动影响。

## 保留颜色接近的细节

`guard` 在 fit 基础上检查两个输入帧同位置的颜色差，以及较好轨迹两端的颜色差。任一项不超过约 4/255 时保留默认修正力度。两项都达到约 20/255 时使用完整的 fit 修正，中间线性过渡。这样可以保护静止笔画，并降低相机移动时细节变淡的风险。

[3× 转镜合成测试](results/edges-1-guard.csv)中，内侧误差相对默认版增加 0.28%，外侧增加 0.04%。[模拟手指](results/detail-1-guard.csv)误差下降 0.27%，指间空隙增加 0.16%。核显与独显的四种固定准星笔画均与默认版逐像素一致。[实录叠加测试](results/hud-1-guard.csv)的字幕实心笔画也未变化，字幕周围误差增加 0.36%。[单侧可见背景](results/layers-1-guard.csv)误差仍增加 0.11%、0.14%。

单独交替测量 guard 和默认版，每个组合测 24 轮。不同轮次间的基线存在小幅波动。

| 默认 → guard，中位数，毫秒 | 2× | 3× | 4× |
| --- | ---: | ---: | ---: |
| [T600](results/timing-1-base-guard.csv) 1080p | 2.097 → 2.101 | 2.648 → 2.656 | 3.426 → 3.446 |
| T600 1440p | 3.693 → 3.708 | 4.850 → 4.829 | 6.458 → 6.497 |
| [Radeon](results/timing-0-base-guard.csv) 1080p | 4.749 → 4.673 | 5.804 → 5.850 | 7.527 → 7.514 |
| Radeon 1440p | 8.059 → 7.968 | 10.236 → 10.215 | 14.804 → 14.611 |

[完整回归](results/full-1-guard.csv)中，guard 的整帧平方误差在 134 组下降，22 组上升。重点关注的 3× 有 43 组改善、9 组退步。建议优先实机试用 guard，保留 fit 对照。两者都存在遗漏增加，实验阶段未切换默认构建。

| guard | RGB 平方误差 | 多余轮廓 | 遗漏轮廓 | 时序误差 |
| --- | ---: | ---: | ---: | ---: |
| 2× | −0.327% | −2.395% | +0.290% | −0.052% |
| 3× | −0.215% | −2.670% | +0.324% | −0.059% |
| 4× | −0.252% | −3.610% | +0.475% | −0.085% |
| 合计 | −0.247% | −3.220% | +0.404% | −0.072% |

运行下方 preview 命令会在实验目录生成 comparison.html，内含本地录像和插帧结果的无损局部图。页面可离线拖动分界线，选择第 69、70 帧的头部与肩甲、右手与地面。只在本地使用，录像和生成页面不随仓库分发。

## 复现

在项目根目录运行 `python -m experiments.visibility.report` 可直接汇总保存的 CSV。重测需要本机游戏录像、VS C++、CMake 和启用 FRAYXEL_AUTO_PAN 的 v0.7.1 Windows x64 Release 构建。下列适配器 1 为 T600，0 为 Radeon。原版、fit、guard 均通过本机原生实时接口与内置标准、性能档纹理测试。

~~~powershell
$clips = (Resolve-Path '..\.test-tmp').Path
$work = Join-Path $clips 'frayxel-visibility'
New-Item -ItemType Directory -Force $work
Copy-Item "$clips\frayxel-071\build\Release\frayxel_gpu.dll" "$work\base.dll"
Copy-Item "$clips\frayxel-071\build\Release\midpoint.hlsl" "$work\base.hlsl"
foreach ($name in 'leak','fit','relative','guard') {
    python -m experiments.visibility.build $work $name
}
foreach ($group in 'leak fit','relative','guard') {
    $names = $group.Split(' ')
    python -m experiments.occlusion.detail $work --names @names
    python -m experiments.visibility.edges $work $clips --names @names
    python -m experiments.occlusion.evaluate $work $clips --names @names
}
python -m experiments.occlusion.evaluate $work $clips --names fit --all
python -m experiments.occlusion.evaluate $work $clips --names guard --all
python -m experiments.visibility.preview $work $clips
python -m experiments.flow17.evaluate $work --adapter 1 --rounds 24 --names base relative --clips $clips
$env:FRAYXEL_VISIBILITY = $work
foreach ($i in 1,0) {
    $env:FRAYXEL_TEST_ADAPTER = $i
    python -m experiments.visibility.strokes $work --adapter $i
    python -m experiments.flow17.evaluate $work --adapter $i --rounds 24 --names base leak fit --clips $clips
    python -m experiments.flow17.evaluate $work --adapter $i --rounds 24 --names base guard --clips $clips
    # FRAYXEL_DLL 指向待核对的 v0.7.2 Release 构建。
    python -m unittest tests.test_visibility
}
~~~
