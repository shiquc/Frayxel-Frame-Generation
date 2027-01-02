# 双轨迹实验方法

测试基线为 `8d2c3e9`，Windows x64 Release，T600 Laptop GPU，D3D11 SDR，RGB8 输入回读。使用[上一轮](../TEST.md)的四个 NPY 缓存和九个经散列及帧段登记核对的 H.264 切片。FXC 10.0.26100.0，MSVC 19.52，Node.js 24。FXC 编译变体时保留了原合成代码已有的符号转换与潜在未初始化警告。测试副本中加入了额外调度和纹理绑定，正式库及其接口保持不变。

## 处理路径

[run.ps1](run.ps1) 在独立目录生成 gpu.cpp 和 midpoint.hlsl 的测试副本。所有新候选都只读取输入端点和现有光流。先计算标准输出，包括固定轮廓保护和 Edge V4，再尝试在外沿 80 px 内修正颜色。每个完整批次与使用正式内嵌字节码的 base 比较。control 保留已编译的测试路径、关闭颜色改动，profiles 组仍执行新增调度。完整批次中间帧逐字节对照失败会中止。按档位检查两组实验的基线计分一致性。

### profiles

[profiles.hlsl](profiles.hlsl) 将上一轮的水平搜索改成单个 D3D11 计算着色器，每对输入调度一次。16 px 网格的每个单元对应一个线程组，中心距边缘 112 px 以外直接跳过。共享内存保存两端的水平亮度梯度，每个梯度沿竖直方向合并五行。在 39 px 以内的重叠区搜索 ±48 px，归一化相关峰值做亚像素拟合。结合对比度、峰值和次峰差，与反向结果一起写入 FP16 四通道纹理，大小为原图每维向上取整除以 16。1080p 约 64 KiB。没有覆盖原光流网格。

[dual.hlsli](dual.hlsli) 在每个输出时刻投影两端，保留正式重建结果与一条可选的水平轨迹。此处前后景归属采用两侧颜色、运动和局部边缘证据，没有物体分割标签或深度。

- blend 优先选置信度高的一侧，要求两端投影都在画面内，按匹配可信度和颜色差混合。跳过基本静止的像素。
- visible 在投影两端再查水平位移和反向置信度。对比两侧相距 1.5 px 的颜色，要求两端结构匹配，优先修正共同的边缘或原运动解释较差的像素。
- limited 对原轨迹有足够分歧的像素才提高替换权重，进一步限制静止区域和颜色变化，单通道浮点改动上限为 0.055。量化后可相差 15 个色阶。

### paths

[paths.hlsli](paths.hlsli) 不调度额外搜索，使用原有两个反向投影位置和当前相位重建两条二维运动轨迹。仅在原轨迹有分歧、起止点及所需邻域可见、运动差距处于 0.9 至 58 px 时重新选择。所有变体保留正式合成结果作为回退。

- color 比较各自轨迹两端的颜色误差。
- context 还检查水平和竖直邻点，让受遮挡一侧的较大误差占较小权重。
- support 还要求原光流至少有一端支持轨迹，并对低分歧像素降权。

两组均未处理投影越界后完全不可见的纹理，未测试 HDR、其他 GPU、其他后端、性能档、游戏呈现及人眼可见闪烁。实验目标为诊断合成环节，不能据此推断更换整个插帧算法的效果。

## 样本和指标

| 组 | 每档计分输出 | 条件 |
|---|---:|---|
| real | 117 | 原有 13 段 1080p 实录，各 3 个标注、3 个倍率，84 个窄条与外沿 80 px 相交 |
| old | 432 | 解析背景及两段原游戏背景，4 种栏杆、4 种速度 |
| extra | 288 | 增加 c374417_870 和 s207921_1160 背景，其他同上 |
| cross | 324 | 柱和栏杆在外沿相交，3 种背景、左右两种位置、2 种样式、3 种速度、各倍率的所有插帧 |
| general | 648 | 72 个已登记的 1080p 通用窗口，取窗口开始处 2×、4×、6× 的每一张插帧 |

合成画面为 800×448。old 和 extra 使用 [layers](../../rail_edges092/local/extras.cpp)。原柱子在外沿以外，不能用于证明边缘遮挡安全。cross 用相同生成器，在 s196949_670、c191705_654 和 s207921_1160 上将背景偏移从 (560,320) 改为 (760,400)，起始帧从相对 24 换到 69。柱移至距左侧或右侧 46 px 的位置，叠加相反方向的运动，固定方块放在对侧。使用样式 0、3 和速度 −1.85、+3.45、−7.35 px/帧。所有片段均来自既有库，多个倍率会复用同一时刻。

CSV 每行一张计分图，区域误差按 RGB 绝对误差求和。roi 是人工窄条或可见栏杆掩膜，rim 是它与外沿 80 px 的交集。edge16、edge80 分别统计全屏四边，full 统计整图。post 和 fixed 仅指合成柱和固定方块，background 是其他所有像素，包含抗锯齿覆盖率低于一半的部分栏杆。实录的 background 为窄条外全部像素。gradient 是贴栏区横纵一阶差分误差。timeRim 是同一合成批次相邻插帧的时间差分相对参考图的绝对误差，按当前帧的边缘栏杆掩膜计分，第一张没有前一插帧。2× 没有这项测量。changed、roiChanged、innerChanged 分别为全图、贴栏、外沿 80 px 以外相对基线变化的像素数，maxChange 为最大单通道差。

统计使用先求和再算相对变化。筛选表跳过相应基线误差为零的条目。单张相对变化对小分母敏感，脚本另列出绝对误差和。多组的基准相同，不把控制组、不同方案或倍率当作独立样本。计时采用 c191705 的 1080p 缓存，每种倍率和变体预热 8 对、交替顺序测 60 对，包含光流和合成打包。配对差值分位数先逐对相减，再取最近秩。排除上传、回读、渲染和呈现。

## 复核与复跑

PowerShell 7 和 Node.js 可独立复核。进入本目录，解压本轮与上一轮数据。最后一条命令生成可直接在本地打开的 HTML 表。

```powershell
$out = Join-Path $env:TEMP ("dual-rail-" + [guid]::NewGuid())
Expand-Archive records.zip $out
Expand-Archive ../records.zip "$out/prior"
foreach($family in 'profiles','paths'){
    foreach($mode in 'all','cross','general','time'){
        node ./audit.mjs "$out/$family" $mode "$out/prior"
        if($LASTEXITCODE){throw "$family $mode"}
    }
}
node ./report.mjs $out "$out/report.html"
```

GPU 复跑沿用[上一轮依赖](../TEST.md)，另需 build/geometry091/frames 下 72 个 NPY 缓存。使用同一提交生成的 Release 嵌入包。从仓库根目录执行以下命令。按电脑选择 DXGI 适配器、FXC 和 FFmpeg。两个目录都在独立输出目录中，各自保留一份私有探针。仅需快速检查时可单独运行 smoke，无需游戏缓存。

```powershell
$out = "../.test-tmp/dual-replay-" + [guid]::NewGuid()
foreach($family in 'profiles','paths'){
    $opts = @{Bundle='build/rail-bundle/Release'; Out=$out; Family=$family; Adapter=1}
    ./experiments/rail_diagnostic092/dual/run.ps1 @opts -Mode all
    foreach($mode in 'cross','general','time'){
        ./experiments/rail_diagnostic092/dual/run.ps1 @opts -Mode $mode -ReuseBuild
    }
}
```

不要将原片、RGB 临时缓存、生成的私有探针或二进制文件打包进记录。
