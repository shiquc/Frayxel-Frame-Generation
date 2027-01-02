# v0.9.2 Ranked Flow 近邻候选对照

**保留 9 项。** 在原排序公式下，追加已读取的四个相邻网格向量后，梯度误差略降，整帧 RGB 误差没有改善，GPU 光流耗时增加。此结果只评价这一种候选扩展。

基线为 `8d2c3e9` 的嵌入着色器。D3D11 SDR，T600 Laptop GPU，1080p。对 [rank.hlsl](../../../frayxel/ranked_flow/rank.hlsl) 中的两个方向都在原 9 项末尾追加 local 的 4 个向量。保留原顺序、同分优先规则、与中心向量的去重阈值、评分公式及全部其他阶段。另编译未修改的 9 项版本，每批输出与正式版逐字节核对，全部通过。

| 档位 | RGB 累计误差变化 | 梯度累计误差变化 | RGB 退步窗口 | 光流配对增量 P50 / P95 |
|---|---:|---:|---:|---:|
| 标准 | +0.00828% | −0.15363% | 41 / 72 | +0.02026 / +0.05725 ms |
| 平衡 | +0.00856% | −0.14974% | 38 / 72 | +0.02093 / +0.05360 ms |

从已有的 72 个实录窗口各取居中一对端点，2×、4×、6× 各测一批，每档共 648 张插帧。与真实中间帧相比，RGB 为整帧三通道绝对误差和，梯度为横纵相邻差分绝对误差和。各倍率的 RGB 变化依次为标准 +0.00786%、+0.01203%、+0.00650%，平衡 +0.01056%、+0.01941%、+0.00300%。不同倍率共享部分帧。差异很小，不能据此判断肉眼可见的画质差异或其他改法的上限。

计时每倍率首个窗口交替预热 8 批，按窗口交替执行顺序。每档 216 对 GPU 计时，同批多张输出只计一次。无其他 GPU、后端、HDR 或游戏内显示测试。

[原始记录](records.zip)仅包含计分和计时表。可在当前目录使用 PowerShell 7 和 Node.js 24 复核。

```powershell
$out = Join-Path $env:TEMP ("rank-check-" + [guid]::NewGuid())
Expand-Archive records.zip $out
node ./audit.mjs $out
```

从仓库根目录用 [原实验](../TEST.md) 的嵌入包、工具和本机的 `build/geometry091/frames` 实录缓存复跑。按实际环境调整 Adapter 和 Fxc。

```powershell
./experiments/rail_diagnostic092/rank_neighbors/run.ps1 -Bundle build/rail-bundle/Release -Out "../.test-tmp/rank-neighbors-$([guid]::NewGuid())" -Adapter 1
```
