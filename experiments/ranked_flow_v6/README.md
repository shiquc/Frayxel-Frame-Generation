# Ranked Flow v6 — learned candidate ranking and ordered scale correspondence

**状态：实验贡献，待上游跨后端验证。** 在 FrameGlide Predict 2.2.6（Build81）的 Metal 移植中，增加长距离候选搜索、20→24→1 的学习式候选排序器、双向一致性及有序尺度匹配。可见区域的合成光流 EPE 显著下降；真实画面总体改善较小，且 GPU 开销增加。上游 D3D11/D3D12/Vulkan/CUDA/Android 默认路径不变，不建议直接默认启用。

这是 [#4 Film Line Flow](../film_line_flow/) 的后续方向，而非修复所有伪影的替代模型。学习部分仅负责从九个匹配候选中打分选取位移，不生成像素，不依赖神经网络运行时。512 点有序尺度映射等后续阶段也参与最终效果；不能将整个流水线的收益归因于神经网络本身。

## 结果（Metal / Apple M1 Max 24 核 GPU）

| 独立合成测试 480 场景 | Build80 | Build81 |
|---|---:|---:|
| 可见区域 endpoint error（px） | 32.205 | **24.349** |
| 可见运动边界 endpoint error（px） | 43.451 | **36.955** |
| 大位移 >40 px endpoint error（px） | 51.847 | **39.730** |
| 不可见区域 endpoint error（px） | 76.379 | 76.220 |
| 细边错配率 | 43.691% | **42.537%** |

另有 37,690 对真实中间帧（6 段，720p 统一采样）：轮廓亮度误差 10.732→10.629（约 -1%），细边错配率 16.049%→16.170%（退步）。高速横向/纵向缩放的重复彩条断裂减少，但条纹仍会偏移、变暗、残影；遮挡、动画头发/服饰仍有错误。720p 离线每对 GPU P50/P95 从 3.01/5.31 ms 增至 8.51/11.31 ms。没有验证 Windows/Linux GPU 的实时预算；不适合直接替换性能档或游戏预测路径。

- [测试范围、复算及取舍](TEST.md)
- [Metal 接入图、资源和训练特征](INTEGRATION.md)
- `model/weights.json`：Fit6 step 2800 的 529 参数（含排序时可省略的输出偏置）；`curve.json`：训练记录。
- `metal/`：实际部署的新增着色器及绑定表；`model/rank81_reference.hlsli`：仅供 HLSL 移植的纯算术参考，**未编译/未验证 Windows**。
- `training/`：原训练及权重导出、合成场景生成、评估脚本和特征采集 shader 变体。
- `results/`：480 个独立合成场景的原始逐场景数值与 GPU 记录；不包含任何影片、用户文件、FrameGlide 应用源码或完整训练缓存。

运行 `python3 verify.py` 可不依赖 GPU 或第三方 Python 包核对权重导出、参考评分及合成数据汇总。
