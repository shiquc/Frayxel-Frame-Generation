# 历史候选在两个端点采到了什么

在[局部历史实验](../invalidation/TEST.md)的同一批输入上，仅对合成组追加坐标读回。代码基线为 `8d2c3e9`。T600 Laptop GPU，D3D11 SDR，标准档 0、平衡档 2。人工标注与速度不会传给着色器。验证范围不含其他硬件、HDR、D3D12、Vulkan、切镜或非等间隔输入。

## 计分

1. 编译时打开 `-TraceEndpoints`。history 将实际用于双线性读色的 A、B 坐标写入独立 FP32 纹理。不同插值相位分占不同的行。每批先清为负数，若改动的栏杆或柱像素没有坐标，立即报错。turn、layer、support、ridge 与 history 共享轨迹，只改变混合权重。
2. [CPU 统计](trace.h)以真实中间帧的可见栏杆或柱掩膜为准。仅统计与正式输出 RGB8 不同的像素。逐像素求三通道绝对误差之和，变好的部分累计为 gain，变差的部分累计为 loss。相对变化以整张对应计分区的基线误差为分母。loss 占比描述新增错误来源，不代表全部误差占比，也不代表净退步。
3. 根据实际坐标在 A、B 的二值掩膜上做双线性插值。判为栏杆的原始像素要求几何覆盖率至少一半，且未被前景柱或固定标记挡住。下文的覆盖值是对这种二值标签的线性采样，不能等同于真实亚像素覆盖率。柱使用自己的二值标签。
4. 同时根据解析速度和当前相位，投影出应在的 A、B 位置，用相同方法采样标签。以栏杆为例，若真实中间点横坐标为 x、第 j 个相位、端点间隔 n、每帧横移 d，则两个投影为 x−jd 和 x+(n−j)d。柱速度为 −0.65d。掩膜只参与 CPU 统计。

| trace CSV 字段 | 含义 |
|---|---|
| visible / sampled | 真实投影 / 历史候选。0 为两端均 ≥90%，1 为其余两端均 ≥50%，2 为其余有端点低于 50%，3 为两端均 ≤10%，4 为投影出画，仅 visible 允许 |
| shift | 最大端点位置偏差。0 为 ≤0.5 px，1 为其余 ≤1 px，2 为其余 ≤2 px，3 为其余更大偏差。4 单独标出沿生成器栏杆编号坐标偏差至少半个间距的样本，优先于前四项 |
| bar | 只在两端标签均 ≥50% 且三个位置远离横杆时核对解析竖杆编号。1 为三个编号相同，2 为有不同，0 为不参与。这是几何编号对照，不是纹理身份的完整证明 |
| pixels / better / worse | 改动像素数 / 其中误差下降或上升的像素数，余下误差不变 |
| base / test | 仅这些像素的基线误差与实验误差。每组 test−base 必须等于 loss−gain |

[audit.mjs](audit.mjs) 要求打开记录后的原计分文件与上一轮逐字节一致，逐帧检查全部分组净误差能精确还原栏杆和柱的变化，栏杆像素数能还原 rimChanged。两次构建的 history 分组必须完全相同。输出的 supported 是 sampled 为 0、1 的并集，mixed 为 2，absent 为 3。rejectAbsent 仅保留 0 至 2 中的改动，其他像素按基线计分。visibleMiss 指真实投影两端均 ≥50% 但实际至少一端低于 50%。这些诊断子集可以重叠，不能直接加总。

## 不使用掩膜的实验

[guard.hlsli](guard.hlsli) 继承 layer，使用同一条历史轨迹。以提案颜色为起点，沿返回原合成颜色的方向度量周围颜色对原合成结果的支持。nearby 分别在两个端点沿运动方向前后 2、4、6 px 搜索，取各自最大支持度的较小值。paired 将运动向量沿原方向增加或减少 4、8、12 px，按当前相位把两个采样位置反向移动，要求两侧都支持同一个备选位移。两种方法只降低当前历史提案的权重，不选入新的颜色。改动色差在 0.025 以下保留原权重。这两种方法只用当前 A、B 及原有历史网格。

cross 在 nearby 上增加垂直于运动方向的同距离采样，corroborate 取消小色差的保护豁免。四种方法均不改变历史位置，也不产生新运动候选。先检查原有 13 段实录的 117 张标注输出和两组合成样本，再复核 5 段连续实录的 380 张输出和 72 个窗口的 408 张输出。均按档位分别统计。前后实验反复使用同一组录像，不能作为独立留出测试。

## 离线验证和 GPU 复跑

在当前目录执行 `./verify.ps1`。需要 PowerShell 7 和 Node.js 24。脚本解压本轮及上轮的计分归档，检查 trace 分组、逐帧配对、历史清空回退、无改动区和共同对照，在临时目录中输出明细。归档只含分组计分表与原始计分表，不含游戏画面。

GPU 复跑从仓库根目录执行。编译器、嵌入着色器、缓存和原片要求见[上轮复现说明](../invalidation/TEST.md)。按本机路径提供 Fxc 和 Ffmpeg。分层诊断只对合成测试打开。通用缓存来自旧版几何实验，光流仍由本轮 v0.9.2 构建计算。

```powershell
$dir = "../.test-tmp/rail-ownership-" + [guid]::NewGuid()
foreach($study in 'invalidation','profile','guard','radial'){
    $trace = $study -in 'invalidation','profile'
    $opts = @{Bundle='build/rail-bundle/Release'; Out="$dir/$study"; Adapter=1; Study=$study; TraceEndpoints=$trace}
    ./experiments/rail_diagnostic092/temporal/run.ps1 @opts -Mode smoke
    $modes = 'stress','offset'
    if(!$trace){$modes += 'marked','sequence','general'}
    foreach($mode in $modes){
        ./experiments/rail_diagnostic092/temporal/run.ps1 @opts -Mode $mode -ReuseBuild
    }
}
```
