# D3D12 增强 HUD 拆分

在同一 D3D12 测试程序中拆分 [#1](https://github.com/shiquc/Frayxel-Frame-Generation/pull/1)，比较无需额外调度的固定轮廓候选。后续在 lite 上加入[四邻域检查](../hud_motion/)，见 [v0.8.4 实现与回归](../../docs/benchmarks/hud084/)。移动提示仍需实录验证，半透明格子内部没有改善。

[对比 v0.8.1 正式版](VERSUS081.md) · [实测与复现](TEST.md) · [高倍率与误伤复核](REVIEW.md) · [固定轮廓](lite.hlsl) · [移动图案](icon.hlsl) · [汇总](results/)
