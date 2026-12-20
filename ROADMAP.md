# Frayxel 开发路线

当前版本为 **v0.7.5**。SDK 负责运动估计和帧合成，宿主负责采集、调度与呈现。

## 已交付

| 版本 | 能力 | 验证 |
| --- | --- | --- |
| v0.7.5 | 一次指定最多五个非等距插帧时刻 | [位置与耗时](docs/benchmarks/timestamps/) |
| v0.7.4 | scRGB、HDR10 PQ | [高光与纹理回读](docs/benchmarks/hdr/) |
| v0.7.3 | 五槽 V2、5× 和 6× | [三后端对照](docs/benchmarks/multipliers/) |
| v0.7.1～2 | 彩色 HUD 保护、遮挡边缘取色 | [HUD](docs/benchmarks/hud/) · [遮挡](docs/benchmarks/occlusion/) |

[开发包](packages/) · [接入指南](docs/integration.md) · [全部实验](experiments/) · [历史评测](docs/benchmarks/)

## 快速转镜实验的取舍

- [快速横移](docs/benchmarks/pan/)已接入。保留[转镜验证方案](docs/benchmarks/rotation/plan.md)，重点观察重复纹理、出入画和前景形变。
- [历史光流](experiments/history/)、[方向稳定](experiments/direction/)和[前景分离](experiments/ownership/)的收益不稳定，暂缓合入。
- [手部形变](experiments/hand_motion/)已在合成横移中复现局部缺损。[轨迹复核](experiments/trajectory/)改善有限，1080p 4× 性能档耗时增加约 11%～17%。

## 待验证

- 用未插帧的连续素材检查手腕、指尖和背景边缘，分开测量画面形变与宿主呈现间隔。
- [GPU 分块](experiments/fusion081/)在[五张显卡](experiments/fusion081/results/MACHINES.md)上表现不同。继续使用原版执行顺序，复测时区分运动和硬切。
- 在 HDR 显示器上联调采集、交换链和呈现。高倍率同时检查掉帧和输入延迟。

## 开发约定

用独立素材验证，记录画质退步、GPU 中位耗时和 P95。未采用的实验留在独立目录。原片、临时构建和训练权重留在仓库外。

[测试方法](tests/) · [工具](tools/) · [SDK 保留规则](packages/) · [历次开发记录](https://github.com/shiquc/Frayxel-Frame-Generation/blob/91ec797f04bb5a6ba70c2068feae73624a7a5896/ROADMAP.md)
