# 诊断方法与复现

## 环境和样本

代码基线为 `8d2c3e9`，含 `e3ac199` 的精度修复，Windows x64 Release，D3D11 SDR，NVIDIA T600 Laptop GPU。探针通过 [bench.cpp](../rail_edges092/bench.cpp) 使用独立编译的 gpu.cpp 和正式嵌入着色器，调用 fxInterpolateRGB 生成完整批次。标准档记 0，平衡档记 2。没有改动 SDK、接口或默认开关。此目录不参与产品构建。

- 实录沿用[原有切片和标注](../rail_edges092/TEST.md)。13 段 1080p 录像各取三个标注时刻，按 2×、4×、6× 取起止帧，每档 117 个计分输出，其中 84 个标注与画面外沿 80 px 相交。标注是贴栏窄条，含空隙、背景和部分 UI。多个倍率共享标注时刻。两档基线的全图、外沿 16/80 px 及窄条累计 RGB 绝对误差均与[第四轮](../rail_edges092/visibility/) cost-spot 的 epsilon 行一致。
- 合成调用 [layers](../rail_edges092/local/extras.cpp)，800×448，解析背景和两种真实游戏背景（s196949_670、c191705_654），每个背景 4 种栏杆，4 种横移速度和 3 个倍率。每档 144 对端点、432 张插值图。可见栏杆掩膜剔除移动柱和固定方块，要求栏杆覆盖率至少一半。前后景运动不同。
- 以上为已用过的固定回归和诊断样本。没有新游戏留出测试、HDR、其他显卡或后端、交换链显示、主观闪烁或实时性能结论。多数变体有 CPU 回读，不适合直接计时。

## 对照方法

1. 对每批读回原始光流、排序结果、一致性处理后的网格和最终网格。原始光流从 confidence 交换后留下的缓存获取。另用同一份 rank.hlsl 的候选构造代码逐个导出 9 项，核对第 0 项逐字节等于排序前网格，并在参与诊断的点检查选中向量与候选吻合。导出的 FP16 候选按与原向量相差 0.15 层像素的阈值过滤，阈值附近会有舍入差。以排序输出做无修改回灌，要求完整 RGB 批次逐字节相同。合成另对最终网格做同样检查。
2. 八组开关组合为 base、noEdge、noLine、noRank 及各组合，none 表示三项同时关闭。noEdge 仅去掉最终 resolveBorder 取色，保留固定轮廓保护和精度处理。noLine 让 correctLines 原样传递。noRank 在排序出口传入原向量，保留搜索调度、一致性处理、1/2 层平滑、新合成等。这里不等价于编译关闭整个 Ranked Flow 或切换到旧 SDK。
3. 排序位于 1/4 亮度层，网格步长相当于原图 16 px，向量乘 4 换算成原图位移。最终网格步长 4 px。按网格中心离图边是否小于 80 px 分组。统计两个方向的采样点，排除场景切换标记。合成取源点和按已知位移投影并四舍五入后的目标点均在可见栏杆掩膜内的点。按端点间二维位移误差不超过 2 个原图像素计为命中。该容差仅用于本实验。这些点所在网格还可能覆盖背景，命中率不等价于最终输出正确率。
4. nearest 只在上述合成采样点选择最接近已知位移的候选。exactRank 直接在这些点写入真实位移，二者均继续经过原一致性处理、细化和合成。exactFine 在最终网格的可见点覆盖位移。对实录没有真值光流，patch 用人工窄条限制诊断范围，分别把两端网格点按时间比例投影到真实中间帧，按 5×5 个间隔 2 px 的 RGB 采样绝对误差选候选，跳过越界块。该代理代价受到重复纹理和遮挡影响。这些方案使用额外答案或标注，只用于定位问题，不能作为线上算法或严格的最优界。
5. [endpoints](endpoints.hlsli) 和 guarded 只用两个输入图像和现有光流。在外沿 96 px 的排序网格上比较全分辨率稀疏色块，保留出画向量并跳过低误差点。guarded 另要求明显的匹配改善和反向一致性。两种变体在独立着色器里运行，不使用标注。
6. [horizontal](horizontal.h) 在外沿 96 px 内为两方向各增加一项局部横移建议。沿竖直方向合并 5 行水平亮度梯度，在最多 39 px 的窗口内比较 ±48 px 的归一化相关，抛物线细化峰值。horizontal 按峰值、对比度和已有垂直位移筛选，supported 还要求峰值与次峰分离，且至少两个邻点支持近似位移。两者都只读取端点和正式排序结果，使用 CPU 候选与 GPU 回灌。nearest10、patch10 则允许诊断选择器使用新增建议，不要求达到两种实际替换策略的置信度。对照时原排序结果仍保留。只测试横移，不推断斜向和旋转的表现。

## 指标

images 表每行一张计分图。full、edge16、edge80 为全图和对应外沿的 RGB 绝对误差和。roi 是实录窄条或合成可见栏杆，rim 是 roi 与外沿 80 px 的交集，area、rimArea 为对应面积。gradient 为 roi 水平与竖直相邻差分相对真值的误差和。changed、roiChanged 为与同批基线相比发生变化的像素数。post、fixed 仅用于合成的遮挡柱和固定方块。edgeGainBound 在 rim 内将 16×16 方块逐块选取候选优于基线的误差差额并求和，需参考答案。汇总百分比按各区误差先求和再计算相对变化。单张极值可能受基线误差小、区域小的影响。

motion 表每行一个端点对的一个区域。total 为方向采样数，chosen、checked、available 分别为排序命中数、一致性处理后命中数和存在可命中候选的点数。missed 为存在命中候选却未选中，rejected、restored 为一致性检查丢失和恢复的命中。fine 行只测最终向量，不比较候选。实录不计算命中，相关列填零。raw 和 best 为替换前后累计位移误差或实录代理代价，swaps 为向量变化大于 0.001 层像素的点数。

## 重算

只需 PowerShell 7 和 Node.js，可在本目录解压 [records.zip](records.zip) 复核全部表。脚本核对配对关系、两档样本、三轮基线、面积、命中计数及新增候选的覆盖关系。

```powershell
$out = Join-Path $env:TEMP ("rail-recheck-" + [guid]::NewGuid())
Expand-Archive records.zip $out
node ./audit.mjs $out all
```

GPU 复跑另需 MSVC、CMake、Windows SDK 的 FXC、FFmpeg 和[之前的素材](../rail_edges092/TEST.md)。在仓库根目录执行，按机器设置适配器和工具位置。复跑会占用约 7 GB 临时空间。脚本沿用已有等长 RGB 缓存，切换解码器时请使用新目录。生成的游戏画面和临时二进制文件留在仓库外。

```powershell
cmake -S . -B build/rail-bundle -A x64 -DFRAYXEL_RANKED_FLOW=ON -DFRAYXEL_LINE_FLOW=ON
cmake --build build/rail-bundle --config Release --target frayxel_gpu
./experiments/rail_diagnostic092/run.ps1 -Bundle build/rail-bundle/Release -Out ../.test-tmp/rail-replay-092 -Adapter 1
```

传入 `-Mode smoke` 或 `-Mode synthetic` 可在没有游戏录像时检查小样本或完整解析背景的基础诊断。两种模式不运行额外的 trial 和 search。完整运行后可用 `-TrialOnly` 重跑两组扩展实验，也可用 `-SearchOnly` 仅重跑横移搜索。
