# 局部历史失效实验方法

沿用[上轮实验环境和指标](../TEST.md)。基线为 `8d2c3e9`，Windows x64 Release，D3D11 SDR，T600 Laptop GPU，等间隔原帧 P、A、B。A 和 B 是待插帧的两个端点。真实中间帧只用于计分。历史仅供合成时重选，不影响当前光流估计。实验代码与正式构建隔离。

## 四种局部判断

每组带相同的 base、control、present、history 四个对照。所有新方案保持 history 的颜色改动上限 0.055。实验分两次构建，实现在 [gates.hlsli](gates.hlsli)。

- invalidation 组的 turn 在 A 上比较指向过去和未来的两个向量。在初估采样点和修正后的 A 端点上，若任一位置两个向量均有足够长度、方向相近且长度相仿，就禁用该像素的历史候选。
- 同组的 layer 在 turn 上检查前后投影的运动分歧、两次历史取样之间的漂移，以及沿预测运动方向两侧 2 px 处的跨帧色差。根据局部风险减小混合权重。
- profile 组在 layer 上比较沿运动方向两侧 2 px 处，相对中心颜色的有符号 RGB 变化。按通道取两端共有的变化量，扣除跨帧差异的一半后截断到非负，再取最大通道。
- support 取两侧较高的共有变化量。ridge 取较低值加上较高值的四分之一，偏向两侧都有支持的细线。两者再除以 0.02 加上拟改动色差的 0.65 倍，饱和后乘入权重。两者都是软权重，无法凭此确认物体身份。

## 样本与检查

- smoke、marked、stress、sequence 复用[前一轮定义](../TEST.md)。全量比较这四组中四个重复对照的全部 CSV 字段。每个构建、每档有 117 张标注输出、648 张合成压力输出、380 张连续输出。36 张 smoke 是压力组子集。标准档为 0，平衡档为 2。
- offset 使用样式 1、2 和每帧 +1.35、−5.15 px，背景为解析图、c374417_870、s207921_1160。每种条件 108 张，合计 324 张。只改 P 中的栏杆和遮挡柱运动，录像背景保持时间顺序，解析背景随生成速度变化。coast 为匀速，partial 的上一段速度为当前的 −0.65 倍，slower 为 1.65 倍。原压力组的 reverse 把整个 P 设为 B。新组不要求 P 与 B 相同。
- general 来自[旧几何实验](../../../geometry091/)的 72 个缓存窗口，28 个 adapt、20 个 showcase、24 个 turn。7 帧窗口 30 个，13 帧窗口 42 个。每个窗口取 P、A、B 为第 0、n、2n 帧。2× 共 72 张，4× 共 126 张，6× 共 210 张。无贴栏掩膜，只评估整圈外沿。素材可能与以往录像重复，不能作为独立新游戏集。
- 两轮之间全部六组都比较四个共同对照。另查每次回放的 control 与正式图像逐字节相同、清空历史后的回退、固定 A/B 的各组对照一致、外沿以外没有改动。P95 按单张误差相对变化排序取第 ⌈0.95N⌉ 个，基线该区域误差为零时不计入排名。累计变化用误差之和计算，不平均单张百分比。
- 未为这一轮新增计时数据。未测显示链路、其他 GPU、HDR、D3D12、Vulkan、非等间隔或切镜检测。

## 复核归档

从当前目录用 PowerShell 7 和 Node.js 24 运行。归档仅包含计分 CSV。

```powershell
$dir = Join-Path $env:TEMP ("history-check-" + [guid]::NewGuid())
Expand-Archive ./records.zip $dir
Expand-Archive ../records.zip "$dir/history"
$prior = "$dir/history"
foreach($study in 'invalidation','profile'){
    $out = "$dir/$study"
    foreach($mode in 'smoke','marked','stress','offset','sequence','general'){
        node ../audit.mjs $out $mode
        if($LASTEXITCODE){throw $mode}
    }
    node ./compare.mjs $out $prior
    if($LASTEXITCODE){throw $study}
    $prior = $out
}
```

## GPU 复跑

从仓库根目录执行。按[原实验说明](../TEST.md)准备嵌入包、编译工具和录像，general 还需要 `build/geometry091/frames` 原始缓存。根据本机 GPU 和路径调整 Adapter、Bundle、Fxc、Ffmpeg。smoke 只需编译环境及嵌入包。

```powershell
$dir = "../.test-tmp/rail-invalidation-" + [guid]::NewGuid()
foreach($study in 'invalidation','profile'){
    $opts = @{Bundle='build/rail-bundle/Release'; Out="$dir/$study"; Adapter=1; Study=$study}
    ./experiments/rail_diagnostic092/temporal/run.ps1 @opts -Mode smoke
    foreach($mode in 'marked','stress','offset','sequence','general'){
        ./experiments/rail_diagnostic092/temporal/run.ps1 @opts -Mode $mode -ReuseBuild
    }
}
```
