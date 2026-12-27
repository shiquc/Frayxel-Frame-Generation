# HUD 运动纹理误保护

在 [lite](../hudparts/) 上复用相邻四个像素，减少把运动纹理当作固定 HUD 的情况。v0.8.4 源码已在标准档、平衡档的 SDR 路径采用 count 的四邻域检查，见[三后端回归](../../docs/benchmarks/hud084/)。

[实验记录与复现](TEST.md) · [逐片段数据](results/scores.csv) · [区域误差](results/areas.csv) · [性能](results/timing.csv)
