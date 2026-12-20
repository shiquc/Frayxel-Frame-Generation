# 快速转镜时的人物与背景运动

**结论**　继续使用 v0.7.1。三种试验只在临时源码副本中编译为 D3D11 探针，常规 SDK 构建不会使用这些修改。保留默认宽搜索。停止对全画面套用转镜修正，后续优先检查前景遮住背景、又移开时的取色。

## 《战神》第 68 至 71 帧

用原片第 68 和 71 帧做 3× 输入，对照第 69、70 帧。以首帧的八处纹理做灰度模板匹配，跟踪横向位移。生成帧只在参考位置周围搜索，可能漏掉大幅跳变。下表用相关系数均高于 0.85 的两处背景展示步长，单位为像素，正值向右。低相关的人物区域只比较参考位置附近的 RGB 误差。

| T600，1080p | 原录像三步 | v0.7.1 三步 |
| --- | --- | --- |
| 柱子 | 50.82、50.49、97.49 | 66.31、66.22、66.27 |
| 地面 | 31.90、31.43、60.28 | 41.26、41.31、41.04 |

这两个位置在生成序列中没有停顿或反转。原片末步位移较大，双帧匀速插值无法从首尾还原中间的速度变化。单段录像无法解释宿主呈现节奏或所有转镜卡顿。

人物头部从首帧到末帧向左约 12 像素。头部中心附近 225 个前向网格中，默认版有 27 个向右超过 96 像素。关闭宽搜索后降至 0 个，但柱子的位移中位数由 199 降至 92 像素，偏离原片约 199 像素的总位移。异常网格数只用于定位这个镜头。

在宽度 201～400 的中间层，`parent` 在局部匹配差且水平先验速度较高时，复查最近的慢速父网格。T600 和 Radeon 的头部异常网格分别从 27 降到 19、26 降到 18。下表为两个中间帧在参考位置附近的 RGB 平均绝对误差，越小越好。人物框也会包含周围景物。

| 1080p，3× | 头部 | 肩部 | 手部 | 柱子 |
| --- | ---: | ---: | ---: | ---: |
| T600 默认 | 17.03 | 32.15 | 23.04 | 14.25 |
| T600 复查 | 16.00 | 32.67 | 23.04 | 14.25 |
| Radeon 默认 | 16.90 | 32.24 | 23.21 | 14.24 |
| Radeon 复查 | 15.89 | 32.76 | 23.21 | 14.24 |

[跟踪数据](results/track-1.csv) · [核显跟踪](results/track-0.csv) · [逐层光流](results/motion-1.csv) · [核显光流](results/motion-0.csv)

## 实录回归

T600 标准版，7 段不同游戏录像，32 组 1080p 和 20 组 1440p 窗口，每组测试 2×、3×、4×。同一窗口会重复用于不同倍率和分辨率。这些是已有回归样本。以下为相对默认版的变化，误差越低越好。

| parent | 整帧平方误差下降 / 上升 / 不变 | 总平方误差 | 多余轮廓 | 遗漏轮廓 | 运动边缘时序误差 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3× | 8 / 17 / 27 | +0.021% | +0.235% | −0.008% | −0.003% |
| 全部 | 34 / 44 / 78 | +0.028% | +0.342% | −0.032% | −0.007% |

《战神》这一组 1080p 3× 的整帧平方误差仍增加 0.076%。最大 PSNR 回退出现在 Spider-Man 第 80 帧起的 1080p 2×，下降 0.062 dB。[全部实录](results/full-1-parent.csv)

## 相机拟合的局限

另两种方案只针对标准版 3×。`grid` 拟合水平转动，在两侧匹配代价较高时尝试相机位移。`split` 再比较局部速度和双向位移之和，按可信度修正两张插帧的采样位置。

合成视场角 80°、90°、100°，每种使用 +5°、−6°、+6° 三组快速转动。统计可见区域两侧各八分之一内双向位移误差超过 2 像素的比例。另加与背景水平速度接近、保持整数匀速的刚性纹理块及细条，独立统计 RGB 均方根误差。细条只模拟狭窄前景。

| T600，1080p，3× | 两侧错误率 | 纯转镜 PSNR 变化 | 纹理块误差 | 细条误差 |
| --- | ---: | ---: | ---: | ---: |
| 默认 | 47.37% | — | 7.28 | 27.29 |
| grid | 4.68% | +0.68 dB | 7.64 | 28.02 |
| split | 4.68% | +2.41 dB | 27.04 | 35.89 |

[1440p](results/geometry-2560-1-grid-split.csv) 和 [Radeon 1080p](results/geometry-1920-0-grid-split.csv) 也出现前景退步。[24 组左右摆动](results/rapid-1920-1-grid-split.csv)中，两方案时序误差分别减少 0.46% 和 4.48%。4 组在输入之间反向的片段中，三版均输出首尾帧副本。[52 组 3× 实录](results/recorded-1-grid-split.csv)中，grid 四项指标均持平，split 的单组平方误差变化绝对值最多 15，轮廓计数未变。没有证据表明这两种方案改善了实录。

## GPU 计时

D3D11 标准版，光流和合成 GPU 时间之和，每对输入生成完整一批，单位毫秒。固定实录输入，8 轮预热，交替顺序测 24 轮。1080p 三组、1440p 两组，表内为各分辨率和倍率的合并中位数。未计宿主采集与呈现。

| 默认 → parent | 2× | 3× | 4× |
| --- | ---: | ---: | ---: |
| [T600](results/timing-1-base-parent.csv) 1080p | 2.084 → 2.088 | 2.654 → 2.653 | 3.419 → 3.433 |
| T600 1440p | 3.693 → 3.699 | 4.860 → 4.845 | 6.449 → 6.475 |
| [Radeon](results/timing-0-base-parent.csv) 1080p | 4.619 → 4.622 | 5.683 → 5.690 | 7.311 → 7.378 |
| Radeon 1440p | 8.094 → 8.247 | 10.120 → 10.291 | 14.493 → 14.955 |

单独测 1080p 3× 合成快速转动，6 轮预热，30 轮中位数。默认、grid、split 在 [T600](results/time-1-grid-split.csv) 分别为 2.625、2.682、2.796 毫秒，在 [Radeon](results/time-0-grid-split.csv) 分别为 5.730、5.626、6.038 毫秒。小差异可能落在波动范围内。

## 复现

仅汇总已存数据可在项目根目录运行 `python -m experiments.layers.report`。重测需本地回归录像、Windows x64 Release 环境和启用 BUILD_TESTING、FRAYXEL_AUTO_PAN 的 v0.7.1 构建。按实际设备调整适配器序号。

~~~powershell
$clips = (Resolve-Path '..\.test-tmp').Path
$work = Join-Path $clips 'frayxel-layers'
$build = Join-Path $clips 'frayxel-071\build'
New-Item -ItemType Directory -Force $work
cmake --build $build --config Release --target frayxel_flow_probe
Copy-Item "$build\Release\frayxel_flow_probe.dll" "$work\base.dll"
foreach ($name in 'grid','split','parent') {
    python -m experiments.layers.build $work $name
}
python -m experiments.layers.evaluate $work $clips
python -m experiments.layers.evaluate $work $clips --adapter 0 --geometry-only
python -m experiments.layers.evaluate $work $clips --width 2560 --geometry-only
foreach ($width in 1920,2560) {
    python -m experiments.layers.evaluate $work $clips --width $width --names parent --geometry-only
}
python -m experiments.occlusion.evaluate $work $clips --names parent --all
python -m experiments.flow15.bench $work --adapter 1 --rounds 30 --candidate parent --rapid
$env:FRAYXEL_LAYERS = $work
foreach ($i in 1,0) {
    $env:FRAYXEL_TEST_ADAPTER = $i
    python -m experiments.layers.track $work $clips --adapter $i
    python -m experiments.flow15.bench $work --adapter $i --rounds 30 --candidate grid --extra split --rapid
    python -m experiments.flow17.evaluate $work --adapter $i --rounds 24 --names base parent --clips $clips
    python -m unittest tests.test_layers
}
python -m experiments.layers.report $work
~~~
