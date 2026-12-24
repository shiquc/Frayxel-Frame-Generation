# Frayxel 开发路线

当前版本为 **v0.8.1**。SDK 负责运动估计和帧合成，宿主负责采集、调度与呈现。

## 已交付

| 版本 | 能力 | 验证 |
| --- | --- | --- |
| v0.8.1 | 三后端性能档使用半分辨率光流和两层 UNORM8 亮度 | [新版实测](docs/benchmarks/half_luma/) |
| v0.8.0 | 三后端新增全分辨率平衡档，保留标准和性能档 | [画质、兼容性与耗时](docs/benchmarks/balanced/) |
| v0.7.5 | 一次指定最多五个非等距插帧时刻 | [位置与耗时](docs/benchmarks/timestamps/) |
| v0.7.4 | scRGB、HDR10 PQ | [高光与纹理回读](docs/benchmarks/hdr/) |
| v0.7.3 | 五槽 V2、5× 和 6× | [三后端对照](docs/benchmarks/multipliers/) |
| v0.7.1～2 | 彩色 HUD 保护、遮挡边缘取色 | [HUD](docs/benchmarks/hud/) · [遮挡](docs/benchmarks/occlusion/) |

[开发包](packages/) · [接入指南](docs/integration.md) · [全部实验](experiments/) · [历史评测](docs/benchmarks/)

## 画质实验的取舍

- [快速横移](docs/benchmarks/pan/)已接入。保留[转镜验证方案](docs/benchmarks/rotation/plan.md)，重点观察重复纹理、出入画和前景形变。
- [历史光流](experiments/history/)、[方向稳定](experiments/direction/)和[前景分离](experiments/ownership/)的收益不稳定，暂缓合入。
- [手部形变](experiments/hand_motion/)已在合成横移中复现局部缺损。[轨迹复核](experiments/trajectory/)改善有限，1080p 4× 性能档耗时增加约 11%～17%。
- [自适应搜索](experiments/search_probe/AXIS.md)改善合成竖移和斜移，[31 组实录复查](experiments/game_library/)中仅 2 组改善、1 组退步。保留现有横移路径。
- [动态 UI](experiments/dynamic_ui/auto/NATURAL.md)在切换球员时可能提前显示新名字。[切镜保护](experiments/cut_guard/)会受黑边干扰，[局部保护](experiments/local_guard/)对最差像素的改善有限。三项均暂缓。

## 待验证

- 用未插帧的连续素材检查手腕、指尖和背景边缘，分开测量画面形变与宿主呈现间隔。
- [GPU 分块](experiments/fusion081/)在六张完成计时的显卡上收益不一。[B580 精度对照](experiments/fusion081/results/MACHINES.md)仍与原版有像素差异，保留原版执行顺序。
- [HDR 窗口测试](experiments/hdr_display/)已观察到 scRGB 和 HDR10 PQ 呈现，待核实全链路位深和真实片源观感。[60 Hz 呈现短测](experiments/presentation/)发现 6× 偶有长间隔，待结合宿主实际采集和输入延迟复查。

## 开发约定

用独立素材验证，记录画质退步、GPU 中位耗时和 P95。未采用的实验留在独立目录。原片、临时构建和训练权重留在仓库外。

**提交与发布约定**　仓库文件、文件名、提交信息和发布内容中不得出现其他帧生成模型的名称、缩写或别称。禁止提交或发布侵犯他人合法权益的内容。涉及第三方材料时，按[来源与授权要求](PROVENANCE.md#后续引入材料时)核对许可并保留必要声明。无法同时满足上述要求的材料不得纳入仓库或发布包。

[测试方法](tests/) · [工具](tools/) · [SDK 保留规则](packages/) · [历次开发记录](https://github.com/shiquc/Frayxel-Frame-Generation/blob/91ec797f04bb5a6ba70c2068feae73624a7a5896/ROADMAP.md)
