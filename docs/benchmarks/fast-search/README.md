# v0.7.0-dev17 · 高速搜索、出入画和帧间连续性

[评测数据](results/) · [实验代码](../../../experiments/flow17/) · [方案取舍与后续计划](../../../ROADMAP.md#快速转镜实验的取舍)

**D3D11 宽搜索候选供 A/B 测试，正式 SDK 保留 dev13。** 标准档部分高速实录有改善。1080p 2× 仍有退步，暂不默认开启。未改 GameFrame、D3D12、Vulkan、实时接口或模型权重。

## 比较方法

[构建脚本](../../../experiments/flow17/build.py)只在临时源码副本中修改着色器。每次只改变指定步骤。

- base 为 dev13 标准档。wide 为同版显式启用 `FXRT_WIDE_MOTION`。
- relative 保留宽搜索的位置、范围和至少 20% 的相对优势条件。把最粗层启动代价和各方向准入代价从 1 降到 0.35，远候选附加惩罚从 0.12 降到 0.05。仍需显式启用宽搜索。未改默认搜索、合成及硬切保护。
- side 沿用原搜索。仅一侧取样越界时，根据另一侧的轨迹误差向画内颜色靠拢。两侧都越界和固定 HUD 保留原处理。60 组中 8 组平方误差减小、52 组增大，1080p / 1440p 多余轮廓计数增加 4.81% / 3.25%。放弃该方案，下一轮须验证画内运动向量本身是否可信。
- combo 用于单独检查 relative 与 [dev16](../motion-edge/README.md) 的网格修正共同启用后的 3× 结果。

## 实录画质

[评测](../../../experiments/flow17/evaluate.py)使用本地约 59.94 fps 的原片，先用横向模板位移挑选运动较大的时间段，并包含附近片段。Skyrim 原生 1080p。God of War 和 Spider-Man 从 3840×2176 取顶部 3840×2160，再缩到 1920×1080 和 2560×1440。每段选择 4 个起点，每个起点以相隔 2、3、4 帧的原图为输入，保留其间原帧作为真值。对应等效输入约 30、20、15 fps。共 20 个起点与分辨率组合、60 批、120 张生成帧。不同倍率共用起点，两个尺寸含相同内容，不能当成独立随机样本。并非每一批都属于纯转镜。

T600 Laptop、D3D11 标准档。ΔPSNR 基于累计 RGB 平方误差。时序采用[已有运动边缘残差差分](../../../frayxel/batch_sequence.py)。多余轮廓以真值边缘两像素范围外的预测边缘计数，是重影的间接指标，也受模糊影响。百分比相对 dev13 默认搜索，负值表示误差或计数下降。

| 尺寸 | 倍率 | 批数 | 原宽搜索 ΔPSNR | relative ΔPSNR | relative 时序误差变化 | relative 多余轮廓变化 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1080p | 2× | 12 | −0.026 dB | −0.015 dB | −0.10% | −0.24% |
| 1080p | 3× | 12 | +0.121 dB | +0.142 dB | −0.54% | −3.87% |
| 1080p | 4× | 12 | +0.795 dB | +0.854 dB | −4.43% | −10.88% |
| 1440p | 2× | 8 | +0.167 dB | +0.241 dB | −0.80% | −4.91% |
| 1440p | 3× | 8 | +1.032 dB | +1.080 dB | −2.91% | −15.67% |
| 1440p | 4× | 8 | +1.050 dB | +1.142 dB | −4.33% | −9.88% |

relative 相对默认搜索改善 30 批、退步 8 批、持平 22 批。最差为 Spider-Man 第 32 帧起点的 1080p 2×，下降 0.172 dB。原宽搜索为 27 / 3 / 30。另抽查已有 15 段素材各首个窗口、三个倍率共 45 批，relative 汇总提高 0.173 dB，时序误差下降 0.58%，原宽搜索时序误差下降 0.71%。未完成全部游戏场景的独立盲测。

## 重复帧与停顿

60 批实录里，各版均未触发硬切标记，连续真值帧、生成帧与相邻输出也没有逐像素完全相同的情况。局部错配、近似重复、帧对之外的卡顿和实际呈现时间仍需分别检查。合并两个分辨率后，relative 的 3× 进入、内部、退出时序误差分别下降 2.37%、1.04%、1.97%，4× 分别下降 8.00%、2.96%、4.87%。

额外测试两种分辨率、两档对比度、96 / 192 / 336 像素匀速平移。种子 17025 的原灰度 336 像素样本上，relative 的 4× 中心模板位移依次为 84、168、252、336 像素。1080p 原宽搜索前三张的相关峰仅 0.42、0.36、0.56，不能据此把峰位置当成真实运动。单一合成样本不代表通用搜索上限。

## 离线诊断

[探针](../../../experiments/flow17/diagnose.py)仅在测试中同步读取最终网格。记录双向平均幅度、硬切标记、端点出界比例以及有效端点中的往返不一致比例。阈值暂取 2 像素加 5% 位移长度，硬切时其余字段为空。原灰度 1080p 336 像素横移中，不一致比例从默认 97.5% 降到 relative 的 13.5%。但有 4 批实录不一致比例下降、画质却退步。暂不将该代理量作为准确失败率写入 SDK，也不让实时调用等待回读。

## GPU 耗时

运行版 DLL，标准档，使用 Skyrim 304、God of War 64、Spider-Man 36 作为起点。每场景每方案预热 8 轮后轮换顺序计时，T600 每组 16 轮，AMD 每组 12 轮。每对输入的光流与合成 GPU 时间，单位毫秒，排除上传、下载、显示和宿主等待。样本仅覆盖选定运动片段，耗时也随匹配结果而变。

| GPU | 尺寸 | 倍率 | 默认 P50 / P95 | 原宽搜索 P50 / P95 | relative P50 / P95 |
| --- | --- | ---: | ---: | ---: | ---: |
| T600 Laptop | 1920×1080 | 2× | 2.045 / 2.580 | 2.060 / 2.570 | 2.058 / 2.575 |
| T600 Laptop | 1920×1080 | 3× | 2.595 / 2.752 | 2.605 / 2.723 | 2.597 / 2.709 |
| T600 Laptop | 1920×1080 | 4× | 3.501 / 3.601 | 3.378 / 3.455 | 3.334 / 3.411 |
| T600 Laptop | 2560×1440 | 2× | 3.653 / 3.764 | 3.649 / 3.748 | 3.635 / 3.705 |
| T600 Laptop | 2560×1440 | 3× | 5.052 / 5.414 | 4.778 / 4.921 | 4.737 / 4.887 |
| T600 Laptop | 2560×1440 | 4× | 6.906 / 7.170 | 6.458 / 6.582 | 6.326 / 6.397 |
| AMD Radeon | 1920×1080 | 2× | 4.694 / 4.891 | 4.749 / 4.874 | 4.738 / 5.277 |
| AMD Radeon | 1920×1080 | 3× | 5.729 / 6.272 | 5.776 / 6.542 | 5.742 / 6.007 |
| AMD Radeon | 1920×1080 | 4× | 7.910 / 8.451 | 7.425 / 7.767 | 7.317 / 7.654 |
| AMD Radeon | 2560×1440 | 2× | 8.156 / 8.606 | 8.355 / 8.474 | 8.101 / 8.577 |
| AMD Radeon | 2560×1440 | 3× | 12.019 / 13.991 | 10.495 / 10.962 | 10.343 / 10.841 |
| AMD Radeon | 2560×1440 | 4× | 18.539 / 19.990 | 15.886 / 17.716 | 15.209 / 17.081 |

部分 4× 片段 GPU 耗时下降，不能外推为普遍提速。AMD 1080p 2× 的 P95 增加约 7.9%，需要扩大样本复测。

## 与 dev16 叠加

在 20 组 3× 实录上单独测试 grid 与 combo。grid 的输出与默认版逐像素相同，combo 和 relative 的汇总误差一致。当前片段未显示叠加收益。测试包只保留 relative，通过现有 D3D11 宽搜索开关启用。

## 复测命令

项目根目录运行，使用本机已有素材和 D3D11 探针。运行计时需将探针替换为构建输出中 runtime 下各自的运行版，保持名称与对应 HLSL 不变。探针 DLL 仅供测试。

```powershell
$clips = '..\.test-tmp'
$out = Join-Path $clips frayxel-dev17-repro
python -m experiments.flow15.build $out base --runtime
python -m experiments.flow16.build $out --names grid --runtime
python -m experiments.flow17.build $out --names side relative combo --runtime
Copy-Item "$out/base.dll" "$out/wide.dll"
Copy-Item "$out/base.hlsl" "$out/wide.hlsl"
python -m experiments.flow17.evaluate $out --clips $clips
python -m experiments.flow17.evaluate $out --clips $clips --three-only --names base grid relative combo
python -m experiments.flow17.evaluate $out --shots runs/v065/shots --names base wide relative
python -m experiments.flow17.evaluate $out --width 1920
python -m experiments.flow17.evaluate $out --width 2560 --names base wide relative
python -m experiments.flow17.diagnose $out --clips $clips
$env:FRAYXEL_FLOW17 = (Resolve-Path $out).Path
python -m unittest tests.test_flow17
$rt = Join-Path $out runtime
foreach ($name in 'base','wide','relative','side') {
    $variant = if ($name -eq 'wide') { 'base' } else { $name }
    Copy-Item "$rt/$variant/frayxel_gpu.dll" "$rt/$name.dll"
    Copy-Item "$out/$name.hlsl" "$rt/$name.hlsl"
}
python -m experiments.flow17.evaluate $rt --clips $clips --rounds 16
python -m experiments.flow17.evaluate $rt --clips $clips --rounds 12 --adapter 0 --names base wide relative
```
