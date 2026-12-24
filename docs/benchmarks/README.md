# 评测报告

[实验目录](../../experiments/) · [多机 GPU 记录](../../experiments/fusion081/results/MACHINES.md) · [复测方法](../../tests/)

## SDK

| 主题 | 版本 | 明细 |
| --- | --- | --- |
| [半分辨率性能档](half_luma/) | v0.8.1 | [三后端回归与三档计时](half_luma/results/) |
| [标准、平衡和性能](balanced/) | v0.8.0 | [三后端回归与 D3D11 耗时](balanced/results/) |
| [任意时刻插帧](timestamps/) | v0.7.5 | [位置、兼容性与耗时](timestamps/results/) |
| [HDR](hdr/) | v0.7.4 | [scRGB 与 HDR10](hdr/results/) |
| [5×、6× 与 V2](multipliers/) | v0.7.3 | [倍率对照](multipliers/results/) |
| [遮挡边缘](occlusion/) | v0.7.2 | [轮廓与画质](occlusion/results/) |
| [HUD](hud/) | v0.7.1 | [准星、文字与显卡耗时](hud/results/) |
| [快速横移](pan/) | dev19 | [三后端验证](pan/results/) |
| [转场检测](scene-cut/) | dev13 | [硬切计时](scene-cut/results/timing.csv) |

## 专题对照

- **实时接口**　[D3D11](d3d11/) · [三后端](backends/) · [静止像素与分段耗时](static/)
- **小物体**　[运动覆盖率](coverage/) · [双向投射](projection/) · [半分辨率边界](half-flow/)
- **训练**　[二维修正](motion-model/) · [三帧监督](supervision/) · [单侧取色](single-side/)
- **转镜**　[双中心搜索](dual-search/) · [左右转镜](rotation/) · [边缘光流](motion-edge/) · [高速搜索](fast-search/) · [方向投票](direction-vote/)

## 早期版本

[v0.6 多帧与原生纹理](v0.6/) · [v0.5 运动搜索与训练](v0.5/) · [v0.4 画质基线](v0.4/)
