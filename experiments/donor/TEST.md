# HUD 采样来源检查

## 问题与方法

参考 [#1 的采样来源检查](https://github.com/shiquc/Frayxel-Frame-Generation/blob/b8dff4d/frayxel/midpoint.hlsl#L1699-L1737)，单独验证背景运动是否会把固定亮色带到旁边。保留实际双线性采样位置，不跟踪全部修复权重，不做图标搜索、边缘图或菜单检测。没有引入新纹理、历史缓存或额外调度。检测使用绿色通道筛选亮度差，再看 RGB 颜色是否接近中性。着色器不使用屏幕区域或游戏信息。

- [source](sample.hlsl) 在两路运动预测明显不同时，检查较亮一路是否偏移超过 1 像素，并在另一帧相同来源位置取色。两帧颜色越一致，越倾向于把这一路的权重转给较暗一路，再进入正常修复流程。
- [guard](sample.hlsl) 在 source 上加目标位置检查。原位两端均须明显暗于较亮一路，原位差异较小，较暗一路须与原位均值接近。能保留更多正常亮边，也容易放过运动背景上的残影。
- [late](late.hlsl) 在融合结束后检查异常偏亮的输出。用原位色差和插帧时刻限制触发范围，再查偏亮一路的原始采样点。降低亮度时以原位时间混合的绿色通道为下限。已混合的颜色可能来自多处，判定来源只是近似。

## 测试范围

独立外部构建，取 v0.8.1 正式 D3D11 SDK 为基线，候选从对应提交 `3a55c08` 编译。标准档、SDR RGBA8、固定 2× 和 4×，不叠加 [stroke](../stroke/TEST.md) 或 [panel](../panel/TEST.md) 的改动。未验证其他后端、档位、HDR、任意时刻和宿主显示。三种方法都只针对偏亮污染，未测试提取透明度或恢复隐藏背景。

复用[已登记](../game_library/tested.csv)的回归片段，核对误伤和真实中间帧，未新增录像。范围、区域和计分沿用 [stroke](../stroke/TEST.md)。每卡每版含三段 720p 实录 960 张和其他四款 1080p 实录 600 张。伐木另测两个连续窗口共 100 对，缺少真实中间帧，仅统计超出两端范围的异常。重点观察 [panel 的 12 张失败帧](../panel/TEST.md)。候选选择期间看过这些片段，不能据此判断未见游戏的表现。

全帧统计 RGB 绝对误差和。像素最大通道误差从 ≥32 变成 ≤8 计为救回，反向记新增大错。区域灰度误差和覆盖整个框，区域异常仅计实录全组灰度极差 ≤16，且生成值与真实中间帧相差 ≥32 的位置。亮度异常可能来自画面本身。百分比为误差或 GPU 耗时变化，不能换算为主观画质和游戏帧率。

## 对照与误伤

[合成文字](halo.py)在相同横移纹理上叠加灰度文字，固定 4×，三种随机背景、两个方向。统计文字覆盖范围外 16 像素邻域内偏亮 ≥32 的样本。完全不透明时，正式版 37508，source 21899，guard 36711，late 36484。65% 不透明时分别为 34804、31758、34570、34418。无字对照都为 77。source 在不透明字内部的偏暗样本从 4928 增至 5765，不能只看外围亮斑。

双卡真实回归中，source 在四款其他游戏全帧新增大错 9556 / 9547 个，只救回 1693 / 1713 个。12 张快捷栏问题帧的固定边框误差增加 4.33% / 4.17%。亮色在原位稳定并不能证明它可从合成结果中移除。

guard 在四款游戏中救回 344 / 348 个，新增 166 / 172 个，全帧总误差接近持平。《WWE 2K24》姓名区灰度误差下降 2.48% / 2.44%，但全图 RGB 误差仍上升约 0.0017%。《怪物猎人世界：冰原》任务文字区误差下降约 0.31%。三段实录的快捷栏误差只下降 0.097% / 0.092%，12 张问题帧的固定边框降幅不足 0.01%，变化较大的空格内部没有改善。以上依次为 T600 和 AMD 1638。

本地对照图按真实帧、正式版、guard 从左至右排列。伐木 608 和姓名 290 根据 T600 对应区域误差改善较大的样本选出。伐木 309 是此前的挥手失败样本。截图只用于定位，未列入仓库。

late 在四款其他游戏中只救回 7 / 6 个，新增 4 / 6 个。三段实录的快捷栏误差降幅均不足 0.002%。它保留了原有修复结果，但也错过多数待修正位置。T600 横移重复栅栏对照中每版 126048 个样本均未超阈值。三版均通过两卡 960×540 和 1281×721 的相同输入及黑白硬切测试。

## 耗时与取舍

复用六组 [固定输入](../stroke/timing.py)，每批光流加合成 GPU 时间，不计 CPU、上传、读回及呈现。每组预热 6 轮，轮换方法顺序。每种方法先按同显卡、同场景、同倍率的中位时间相对正式版取增幅，再取六场景中位数。首轮每组 32 次。

| 方法 | T600 2× | T600 4× | AMD 2× | AMD 4× |
|---|---:|---:|---:|---:|
| source | +0.53% | +1.27% | +4.97% | +4.30% |
| guard | +0.41% | +1.18% | +3.12% | +2.36% |
| late | +0.36% | +1.19% | +2.04% | +0.11% |

guard 单独和正式版交替复测 64 轮，T600 在 2× 和 4× 分别增加 0.36% 和 1.20%，AMD 分别增加 3.53% 和 4.44%。AMD 在 12 组中有 7 组超过 3%，最高 5.35%。未锁频，首轮与复测有波动。首轮 T600 的 hunter 2× 也出现过 P95 增幅 66.70%，复测该组为 0.34%，不宜只看单轮尾部数据。详细数值见 [time.csv](results/time.csv)。

结论是保留 guard 的目标位置核对思路，三版均不合入。单独压制亮色来源能清掉一部分残影，却无法补回已缺失的边框或恢复透过面板的背景。若继续，优先验证局部稳定轮廓对目标位置的保护，需同时控制移动场景误伤。

## 复现

在仓库根目录使用现有 Python 环境。外部原始结果在 `.test-tmp/frayxel-donor083`，保留逐帧记录和局部裁剪。另选空目录复测。ab 为两种前置判断，late 为后置判断，recheck 为独立计时。pre 的预跑和 quick 的筛查与正式回归重叠，不计入汇总。两轮同名基线行须完全相同，跨轮不可重复累加。

~~~powershell
$work = Join-Path (Resolve-Path ../.test-tmp) 'donor-replay'
python -m experiments.donor.build $work source guard late
python -m experiments.panel.sanity $work source guard late
foreach ($run in 'ab','late') {
    $out = Join-Path $work $run
    $names = if ($run -eq 'ab') { 'source','guard' } else { 'late' }
    foreach ($card in 1,0) {
        foreach ($scope in 'adj','other','all') {
            python -m experiments.stroke.check $work $out $scope $card @names
        }
        python -m experiments.panel.cells $work $out $card @names
    }
    python -m experiments.stroke.stress $work "$out/stress.csv" @names
    python -m experiments.donor.halo $work "$out/halo.csv" @names
}
python -m experiments.stroke.timing $work "$work/ab" 32 source guard late
python -m experiments.stroke.timing $work "$work/recheck" 64 guard
python -m experiments.donor.examples $work "$work/inspect" guard
python -m experiments.donor.summary $work "$work/results"
~~~
