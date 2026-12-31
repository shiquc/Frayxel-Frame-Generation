# 栏杆分区校正 · 标准档与均衡档

v0.9.2 源码在 Windows D3D11 标准档和平衡档（均衡档）的全分辨率 SDR 纯光流中默认采用[模式 128](README.md)。感谢 lrylnx 在 [PR #4](https://github.com/shiquc/Frayxel-Frame-Generation/pull/4) 中提供 Film Line Flow v1。Windows 版本保留线条匹配，增加分区和斜线保护，未使用微型网络。[性能档](PERFORMANCE.md)保持原逻辑。

以下实验用 v0.9.1 独立 CPU 输入探针完成。均衡档复用标准着色器和全分辨率光流，按 D3D11 实时 SDR 的设置启用紧凑亮度，最细两层为 R8G8_UNORM。未验证游戏内实时呈现或其他后端。

T600 上 2× 每个窗口各算一次整帧 8 位 RGB 平均绝对误差，比较开启与关闭时各自的等权均值。负数代表改善。两档数据来自相同样本。

| 样本 | 标准档 | 均衡档 |
|---|---:|---:|
| 原始游戏 108 组 | 0 | 0 |
| 游戏叠加合成栏杆 120 组，整帧 | −7.82% | −7.84% |
| 同一批 120 组，仅栏杆及边缘 | −9.29% | −9.30% |
| 纯合成 324 组，整帧 | −6.74% | −6.74% |
| 552 组整帧均值 | 7.533 → 7.068 | 7.533 → 7.068 |
| 整体误差变化 | −6.17% | −6.17% |
| 改善 / 持平 / 退化 | 177 / 359 / 16 | 177 / 358 / 17 |
| 最差整帧变化 | +2.75% | +4.70% |

两档的逐例变化中位数均为零。最差例均为快速平移的合成平行线 `flat_16_26.5_1`。混合样本两档各有 40 组改善、78 组持平、2 组退步，最差分别为 +2.39% 和 +2.42%。原始游戏 108 组和单独测的 72 组 6×，每档开关前后都逐像素一致。没有专门收集原生密集栏杆录像，无法估算玩家平均收益及闪烁变化。

1080p 6× 五类输入每批五帧，GPU 时间增量取 20 轮配对差的中位数，再列出不同输入间范围。T600 标准档 +0.034–0.270 ms、均衡档 +0.040–0.192 ms，AMD 核显标准档 +0.097–0.491 ms、均衡档 +0.086–0.381 ms。未计 CPU 传输和显示。均衡档画质在 T600 上测量。

## 接入后复核

在 T600 上向 D3D11 V2 实时接口提交相同的 RGBA8 端点，核对三档各 552 张 2× 中间帧的整帧 MAE。标准档、平衡档均与各自的 128 记录一致，性能档与原有模式 0 一致。该检查比较每帧的误差值，不等同于逐像素比较。原始记录见 [integration.zip](integration.zip) 和 [校验文件](integration.zip.sha256)。其中 `quality.csv` 的档位 0、1、2 分别为标准、性能、平衡，baseline 为原档位，expected 为预期，actual 为实时接口实测。

另用 `frayxel_rt_bench --profiles` 分别测试 v0.9.2 Release 默认构建和 `-DFRAYXEL_LINE_FLOW=OFF` 对照构建。以下为 T600、1920×1080、6× 每批五帧的光流加合成 GPU 毫秒数。每种输入按相反顺序跑两轮，每轮预热 8 次后测 20 次，按 40 次中位数相减。不同构建间存在频率和负载波动，不与上面的实验探针计时混算。

| 输入 | 标准档 关 → 开 | 平衡档 关 → 开 |
|---|---:|---:|
| 原画面 adapt-c169637_1009 | 5.374 → 5.460 | 4.787 → 4.846 |
| 同画面叠加 20% 高度的竖栏，间距 8 px，位移 7.5 px | 5.486 → 5.826 | 4.802 → 5.079 |

默认构建与关闭构建各通过 6 项 CTest，并在另一张显卡上复测实时接口。默认构建的 `tests/realtime.cpp` 增加了可独立复现的移动竖栏用例，校验标准档和平衡档相对解析中间帧的误差。

## 复算和看图

均衡档数据见 [balanced.zip](balanced.zip) 和 [校验文件](balanced.zip.sha256)。从仓库根目录复算。

~~~powershell
$d='experiments/film_line_flow_win/bands'
Expand-Archive "$d/records.zip" build/film091-review-standard -Force
Expand-Archive "$d/balanced.zip" build/film091-review-balanced -Force
python -B "$d/compare_tiers.py" build/film091-review-standard build/film091-review-balanced
python -B "$d/report.py" build/film091-review-balanced
~~~

重跑需本机缓存、标准档原始 CSV 在 build/film091/bands 内，以及 [分区实验](README.md) 的工具链。对比页仅在本地生成，导出 PNG 后核对像素及整帧误差。默认放大区域优先展示差异明显的位置，可点击全景重新定位。

~~~powershell
& "$d/build.ps1"
python -B "$d/test.py" 1 --balanced real transfer overlay fresh lines hold angles six
foreach ($card in 1,0) { python -B "$d/measure.py" $card --balanced }
python -B "$d/capture.py"
python -B "$d/capture.py" --balanced
Invoke-Item build/film091/bands/gallery/index.html
~~~
