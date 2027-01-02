# 历史轨迹实验方法

代码基线为 `8d2c3e9`，Windows x64 Release，T600 Laptop GPU，D3D11 SDR。使用 [上一轮](../TEST.md) 的原片、标注和编译环境。本目录不参与 SDK 构建。

## 运动与合成

只读等间隔原帧 P、A、B。用正式管线对 P、A 求双向运动，保存最终 FP16 四通道网格，间距 4 px。1080p 为 480×270×8 字节，约 0.99 MiB。对 A、B 正常估计光流和合成，再用同一份 A、B 光流重新合成所有变体。真实中间帧只在 CPU 计分时读取。标注、掩膜和给定的合成速度不传入候选着色器。区别于[早期历史实验](../../history/)，这次不替换金字塔中的原运动向量。

[history.hlsli](history.hlsli) 在固定轮廓和 Edge V4 之后执行，仅处理外沿 80 px。检测当前两个方向的重建分歧和端点色差。对于相位 t，用候选速度 v 初估 A 端位置 p−tv，在该位置再次读取候选，按更新后的位移对 A、B 采样。两端必须在画面内，要求候选颜色差小于原路径残差构造的代价。再按置信度和相位向新颜色靠近。

| CSV 代号 | 对照 |
|---|---|
| base | 正式版 fxInterpolateRGB 生成完整批次 |
| control | 原合成代码重新编译，关闭新增分支，所有中间帧均要求与 base 逐字节相同 |
| present | 相同的重选条件，候选从当前 A→B 网格读取，不绑定历史纹理 |
| history | 候选为上一批 A→P 的反向位移，颜色改动上限 0.055 |
| cycle | 增加 P→A 往返检查，排除上一端不可见、与当前运动方向矛盾或与两侧均偏离过大的轨迹 |
| local | 在 cycle 上复查邻域颜色及速度分歧，将颜色改动上限减至 0.027 |

历史变体使用相同的上一对光流。对每对输入重新求上一批运动，便于对照和排除累计反馈。没有依赖已生成的插值图，也没有使用未来的第三张图。没有为正式 SDK 引入历史状态或改变按需合成接口。

## 样本

- marked 取 13 段已登记的 1080p 录像，各取 3 个标注时刻和 2×、4×、6× 共 117 个计分输出。其中 84 个标注窄条与画面外沿 80 px 相交，窄条含栏杆空隙及背景。各倍率间有重叠。与[原诊断](../)逐行比较基线的整图、外沿、窄条、交集、面积和梯度误差。
- sequence 取 c374417、f126878_532、s196949_670、c191705_654、s207921_1160 各段内第 24 至 72 帧，逐批覆盖这 48 个间隔。4× 每段 12 批，6× 每段 8 批，每档 380 张插帧。以整幅图外沿为单位，没有连续的栏杆真值掩膜。2× 的两个端点差分之和等于中间帧误差的两倍，故不重复纳入。
- stress 使用 800×448 解析背景、c191705_654 和 s196949_670 背景，样式 0、3，速度 −1.85、+3.45、−7.35 px/帧，2×、4×、6×。生成器沿用 [layers](../../rail_edges092/local/extras.cpp)，将反向遮挡柱移至左侧 46 px 附近，固定方块移至右侧。每种历史条件 162 张输出。四种条件保持同一 A、B 和同一参考帧，仅改变历史。coast 使用正常前一帧 P，reverse 设置 P=B，模拟上一批沿相反方向运动后原路回转。paused 设置 P=A，模拟静止后启动。reset 给缓存写入场景切换标记，检查回退。后者只检验失效标记的处理，不能证明实际切镜检测的召回率。
- time 在 c191705 1080p 片段上预热 8 对后每种倍率和方案交替计时 60 对，光流和合成打包的 GPU 时间相加后逐对相减。上一批光流已在计时前准备好，代表连续播放有缓存时的开销，不含冷启动重算、输入上传、回读或显示。现有公开 SDK 没有提供此实验缓存。

## 指标与边界

按基线每区累计 RGB 绝对误差计算变化。full 为整图，edge80 为最外 80 px，roi 为人工窄条或合成可见栏杆，rim 为 roi 与 edge80 的交集。area、rimArea 为对应像素数。gradient 计算 roi 内横纵相邻差分误差。post、fixed 为合成柱与固定方块。background 为剩余像素，实录中包含整个窄条以外区域。changed、rimChanged、innerChanged 为整图、交集、外沿之外发生变化的像素数，maxChange 为最大单通道变化。

edgeTime 为每个像素的有符号重建误差从上个时刻到当前时刻的变化绝对值，包含原帧进入和离开插值批次的两步。rimTime 取当前时刻的边缘栏杆掩膜。只对 sequence 和 stress 的连续批次求和解释。marked 表中的单点时间差分不代表连续播放。该指标不能直接换算为肉眼可见的闪烁。实录仅为既有三款游戏固定回归，合成急转向是可重复的压力测试，不代表实录发生概率。

## 复核

在本目录使用 PowerShell 7 和 Node.js。对照脚本核对历史条件下基线及 present 一致、控制组相同、失效回退、区域误差、样本配对和两档数据。原始输出只归档计分和计时表。

```powershell
$out = Join-Path $env:TEMP ("rail-history-" + [guid]::NewGuid())
Expand-Archive records.zip $out
Expand-Archive ../records.zip "$out/prior"
foreach($mode in 'smoke','marked','stress','sequence','time'){
    node ./audit.mjs $out $mode "$out/prior"
    if($LASTEXITCODE){throw $mode}
}
```

GPU 复跑按[上一轮依赖](../TEST.md)准备嵌入包、MSVC、CMake、FXC、FFmpeg 及素材。从仓库根目录执行。Adapter 按本机枚举选择，工具不在 PATH 时传入 Fxc 和 Ffmpeg 的完整路径。独立 smoke 不需要原片。

```powershell
$out = "../.test-tmp/rail-history-" + [guid]::NewGuid()
$opts = @{Bundle='build/rail-bundle/Release'; Out=$out; Adapter=1}
./experiments/rail_diagnostic092/temporal/run.ps1 @opts -Mode smoke
foreach($mode in 'marked','stress','sequence','time'){
    ./experiments/rail_diagnostic092/temporal/run.ps1 @opts -Mode $mode -ReuseBuild
}
```
