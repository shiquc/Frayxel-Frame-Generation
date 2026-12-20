# 遮挡边缘实验 · v0.7.2 候选

以 v0.7.1 D3D11 标准版为基线。未改变 SDK 的默认合成、性能档、模型或接口。实验 DLL 仅供本机 A/B 对比。D3D12、Vulkan 和 HDR 未测试。

## 结论

在两个运动方向都不确定时，降低颜色替换的强度可以减少一部分假轮廓。代价是部分真实边缘也变淡了。快速转镜中的错误位移仍然存在，暂时保留 v0.7.1。下一步可优先检查窄前景在低分辨率运动场中的覆盖率。

## 试验过程

先在 6 个录像窗口、1080p 及源尺寸允许的 1440p、3× 和 4× 共 22 组上比较。画质均使用 T600 Laptop GPU，结果为对基线的相对变化，负数表示误差减少。

| 方案 | RGB 平方误差 | 多余边缘 | 遗漏边缘 | 运动边缘时序误差 |
| --- | ---: | ---: | ---: | ---: |
| bias | +0.080% | +0.244% | −0.079% | +0.012% |
| smooth | +0.035% | +0.011% | +0.143% | +0.030% |
| repair | −0.439% | −4.412% | +1.315% | −0.170% |

- bias 在两个方向的匹配误差都较高时减小最终混合中的权重偏移。smooth 在此基础上提高原位置颜色的回退下限。两者均未稳定减少假轮廓。
- probe 单独读取 4× 正中时刻修正前、修正后的候选颜色。对 11 组实录中属于多余轮廓且至少一通道误差超过 32/255 的 222187 个像素，修正前 49.61% 至少有一个候选颜色在阈值内，修正后为 32.45%。这两个阶段之间包含双向修正和端点混合，不能把差额全部归因于单一步骤。修正后即便知道参考颜色，单靠两个候选的线性混合也只有 33.21% 可以达到阈值。诊断 DLL 对上述每组的中间帧都与基线逐像素一致。
- repair 仅将纯光流标准档 repairWeight 中的衰减系数由 3 改为 6。较好轨迹自身的归一化颜色误差达到 1/6 后不再用它替换另一侧。未增加纹理读取、历史帧或调度，不修改运动搜索。probe 不进入此 DLL。

## 扩大验证

7 段游戏录像，156 组，312 张生成帧，包含筛选窗口。重叠窗口和同源不同分辨率会重复使用素材。多余边缘为输出中找不到对应参考边缘的像素，遗漏为反向计数，使用 Canny 60/140 和 5×5 容差。时序误差为运动边缘区域相邻帧的有符号 RGB 误差差值的绝对值之和，包含首末原帧。每列先求和再计算变化，非主观流畅度评分。

| repair | 组数 | 多余边缘 | 遗漏边缘 | 时序误差 |
| --- | ---: | ---: | ---: | ---: |
| 1080p 2× | 32 | −1.89% | +0.56% | −0.006% |
| 1080p 3× | 32 | −2.22% | +0.55% | −0.036% |
| 1080p 4× | 32 | −2.83% | +0.81% | −0.075% |
| 1440p 2× | 20 | −2.90% | +0.79% | −0.019% |
| 1440p 3× | 20 | −3.23% | +0.73% | −0.043% |
| 1440p 4× | 20 | −4.30% | +0.84% | −0.090% |
| 总计 | 156 | −3.29% | +0.74% | −0.059% |

133 组 RGB 平方误差下降，23 组上升，汇总下降 0.337%。120 组多余边缘减少，但仅 20 组遗漏减少。足球和摔角片段的运动边缘时序误差分别增加 0.199% 和 0.088%。22 组带测试 HUD 的画面中，绿色准星 1100 个笔画像素与原版完全相同。

另用 24 组合成平移分离前景与可见背景。仅一侧可见的背景平均绝对误差分别增加 0.099% 和 0.183%。8 像素细条在正中时刻的高误差像素中，修正前仅 0.19% 至少一个候选在阈值内。18 组简化的手指轮廓中，手指区域平均绝对误差下降 0.29%，指间背景增加 0.20%。这项结果仅适用于合成形状。

## 计时与复现

D3D11 1080p RGBA8，三组固定输入和 2× 至 4× 交替计时，预热 8 轮，分别采集 32 和 48 轮。光流加合成的汇总 GPU 时间中位数，T600 两轮变化 +0.14%、+0.11%，AMD Radeon Graphics +1.91%、−0.21%。未测采集和呈现。双卡均通过 9 项运动、准星和转场检查。

从 v0.7.1 源码根目录运行，使用 Windows x64、VS C++、CMake 和项目 Python 依赖。将对应 Release 版 frayxel_gpu.dll 复制为实验目录中的 base.dll。录像目录和计时样本沿用 flow17、flow18 和 hud 的本机数据，原始素材不随包分发。

~~~powershell
$work = (Resolve-Path '..\.test-tmp\frayxel-072').Path
$clips = (Resolve-Path '..\.test-tmp').Path
foreach ($name in 'bias','smooth','repair','probe') {
    python -m experiments.occlusion.build $work $name
}
python -m experiments.occlusion.evaluate $work $clips
python -m experiments.occlusion.evaluate $work $clips --names repair
python -m experiments.occlusion.evaluate $work $clips --names repair --all
python -m experiments.occlusion.report "$work/full-1-repair.csv"
python -m experiments.occlusion.diagnose $work $clips
python -m experiments.occlusion.detail $work
python -m experiments.occlusion.time_gpu $work $clips --names repair
python -m unittest tests.test_occlusion
~~~

[完整实录汇总输入](results/full-1-repair.csv) · [候选颜色诊断](results/probe-1.csv) · [合成手指轮廓](results/detail-1-bias-smooth-repair.csv)
