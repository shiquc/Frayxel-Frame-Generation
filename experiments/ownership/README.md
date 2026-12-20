# v0.8.0 预研 · 快速转镜中的前景运动复查

**已暂缓，保留 v0.7.5。** [最后一轮验证](FINAL.md)中，历史判断减少了新增的方向反复，也抵消了头部改善。下文保留此前各轮记录。

第 3 层重新搜索能改善《战神》的头部红纹，但肩甲可能退步，跨批次疑似反向次数增加。4 像素细杆依然没有找回。暂不进入正式着色器、SDK 或安装包。

## 实验方法

Windows x64，D3D11 标准版、全分辨率光流、SDR。用[独立探针](build.py)在第 3 层光流完成之后、传播到细层之前增加一次[双向复查](recheck.hlsl)。此层宽高为原图的 1/8，单元间距相当于原图 32 像素。使用已有亮度图和双向运动网格，额外写入一张 RGBA16F 网格。1080p 为 60×34，1440p 为 80×45，像素数据分别占 16,320 和 28,800 字节，不含驱动对齐。没有新增历史帧。

只有中心加权的九点亮度差之和达到 0.22，且原运动正反向往返误差达到本层 1.25 像素时才搜索。候选的差值不高于原来的 60%，且不高于 0.30，落点需避开画面边缘。模式 0 为 v0.7.5，十位 3 表示第 3 层。不同构建的编号仅在组内有效。

- full 先在两个方向各搜索 ±6 像素，13×13 共 169 个位置。31 直接采纳，32 要求反向网格支持，33 额外允许由更大范围和对端匹配改善来确认。
- compact 先选一个起点再做 3×3 细查。31 使用间距 3 的 5×5 搜索，32 使用间距 2 的 7×7 搜索，33 从反向网格取九个候选。三者均要求新位置的往返误差不超过 1.75 像素。
- guard 只复查长度超过 4 的原向量，只接受更短且与原向量相差至少 3 的替代运动。
- support 沿用 guard，并要求四邻域中至少一处也有取色改善及反向运动支持。下文展示 support 31，其跨批次疑似反向增量在三种精简策略、每种三个模式中最小。

## 人物与细杆

取《战神》第 68 和 71 帧做 3×，录像第 69、70 帧仅供对照。头部附近 225 个最细网格中，向右超过 96 像素的数量在 T600 上从 27 降至 4，AMD 核显从 26 降至 4。观察区含背景，这一计数不能直接解释为错误数。第 3 层局部修正会影响后续三层的候选选择，见[逐层回读](results/compact/grid.csv)。

沿用[上一轮三个固定框](../confidence/evaluate.py)，统计 RGB 至少一个通道差值超过 32/255 的像素数。下表从 v0.7.5 对比到 support 31。

| 画面 | 头部 | 肩甲 | 斧刃 |
| --- | ---: | ---: | ---: |
| [T600](results/support/regions-1.csv) 第 69 帧 | 5296 → 4063 | 10496 → 10878 | 5034 → 5034 |
| T600 第 70 帧 | 5937 → 5493 | 13480 → 13373 | 7876 → 7876 |
| [AMD](results/support/regions-0.csv) 第 69 帧 | 5128 → 3946 | 10508 → 10908 | 5026 → 5026 |
| AMD 第 70 帧 | 5996 → 5618 | 13643 → 13552 | 7886 → 7886 |

[黄杆测试](results/support/rod-1.csv)沿用上一轮 640×360 合成场景，背景向右移动 48 像素，黄杆向左移动 16 像素。按首帧黄杆的 880 个像素分别查对应网格，同一网格可能被统计多次。第 3 层到最细层全部落在背景位移的 2 像素容差内。第 4 层也没有得到正确前景位移。基础版和所有 support 模式在中点应有的 880 个像素中，完全还原黄色的数量均为 0。两边都指向背景时，往返误差可以很小，复查可能根本不会启动。

## 实录及连续性

7 段游戏、20 个 1080p 窗口，首轮每段取一个窗口，扩展另取 13 个，各做 3× 和 4×。T600 下表合计 40 批、100 张生成帧。重复使用已有录像，不能外推到未测游戏。每列先合计再与同轮基线比较，负值为误差减少。轮廓用 Canny 60/140 和 5×5 容差，时序误差为运动边缘有符号 RGB 误差的相邻帧变化绝对值之和。

| 方案 | 平方误差 | 多余轮廓 | 遗漏轮廓 | 时序误差 | 平方误差改善 / 退步 / 持平 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [compact 31](results/compact/check.csv) | −0.1049% | −0.5314% | −0.0538% | −0.0542% | 30 / 10 / 0 |
| [guard 31](results/guard/check.csv) | −0.0537% | −0.2466% | −0.0029% | −0.0284% | 22 / 10 / 8 |
| [support 31](results/support/check.csv) | −0.0327% | −0.2018% | −0.0057% | −0.0226% | 19 / 11 / 10 |

support 31 的《蜘蛛侠》80 开头 4× 和《上古卷轴》312 开头 3× 平方误差分别增加 0.185% 和 0.131%。[核显首轮](results/support/radeon.csv)14 批平方误差下降 0.1139%。只在 compact 做了额外的 [2×、5×、6×](results/compact/rates.csv) 与 [1440p](results/compact/high.csv) 筛查，未验证 support 在这些组合的画质。compact 33 在个别镜头退步超过 9%，不采用。

[连续实录检测](../direction/continuity.py)取战神 3×、蜘蛛侠 4×、上古卷轴 6×，每段检查 10 个原帧交界。在基线局部运动基本一致的网格上，比较指向前帧的向量取反后与指向后帧的向量。两者长度均达到 2 像素且点积小于 0，记作一次疑似反向。该指标会受遮挡影响，不能等同于实际播放卡顿。

| GPU | 采样网格数 | v0.7.5 | compact 31 | guard 31 | support 31 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [T600](results/support/boundaries-1.csv) | 1453893 | 2206 | 2461 | 2385 | 2334 |
| [AMD](results/support/boundaries-0.csv) | 1453481 | 2207 | 2449 | 2394 | 2352 |

## 耗时与复现

[双卡计时](results/support/timing.csv)使用 3×、战神 68 和蜘蛛侠 36，每个窗口预热 6 轮，记录 24 轮，每轮随机打乱配置。合并两个窗口等量样本，单位 ms，表内为中位数 / P95。GPU 时间戳包含光流、复查与合成，不含 CPU、传输和呈现。没有测试 D3D12、Vulkan、HDR 或性能版。

| GPU | v0.7.5 | support 31 | 中位数变化 |
| --- | ---: | ---: | ---: |
| T600 1080p | 2.812 / 2.938 | 2.844 / 2.949 | +1.14% |
| T600 1440p | 5.055 / 5.112 | 5.094 / 5.167 | +0.78% |
| AMD 1080p | 6.110 / 6.642 | 6.250 / 6.952 | +2.28% |
| AMD 1440p | 10.661 / 11.376 | 10.864 / 11.791 | +1.90% |

从仓库根目录运行。使用开启 BUILD_TESTING、FRAYXEL_AUTO_PAN 的 v0.7.5 Release 构建、Windows x64、Python、NumPy、OpenCV、MSVC 与 CMake。$clips 为既有素材根目录，$work 为仓库外的独立目录。各组复用之前的实验工具与 DLL 名称，必须在各自子目录运行。页面包含实录，仅供本地查看。

~~~powershell
cmake --build $build --config Release --target frayxel_assets frayxel_flow_probe
python -m experiments.ownership.build $work "$build/Release"
foreach ($name in 'full','compact','guard','support') {
    $p = Join-Path $work $name
    python -m experiments.direction.evaluate $p $clips --rates 3 4 --modes 31 32 33 --name screen
    if ($name -eq 'full') { continue }
    python -m experiments.direction.evaluate $p $clips --split check --rates 3 4 --modes 31 32 33 --name check
    python -m experiments.direction.evaluate $p $clips --rates 3 4 --adapter 0 --modes 31 32 33 --name radeon
    foreach ($i in 1,0) { python -m experiments.ownership.inspect_grid $p $clips --adapter $i }
    python -m experiments.direction.validate $p $clips --timing --modes 31 32 33 --rounds 24
    if ($name -ne 'support') {
        python -m experiments.direction.evaluate $p $clips --split sequence --modes 31 32 33 --name sequence
        python -m experiments.direction.validate $p $clips --modes 31 32 33
    }
}
python -m experiments.direction.evaluate "$work/compact" $clips --split check --rates 2 5 6 --modes 31 32 --name rates
python -m experiments.direction.evaluate "$work/compact" $clips --width 2560 --rates 3 6 --modes 31 32 33 --name high
python -m experiments.ownership.preview "$work/support" $clips
python -m experiments.ownership.report $work
python -m unittest tests.test_ownership
~~~

无需录像即可执行 python -m experiments.ownership.report experiments/ownership/results 重算汇总。共享原帧的后续检验见[收尾记录](FINAL.md)。
