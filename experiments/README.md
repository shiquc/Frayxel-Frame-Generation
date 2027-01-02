# 实验目录

本页保留各主题的结论。构建、回归测试、便携工具和录像查重依赖的文件保留在原目录。正式功能见[版本实测](../docs/benchmarks/)。

**历史记录**　标有「归档」的链接打开整理前的固定版本。38 个历史主题的报告、原始数据和脚本也保存在[离线包](archive084/records.zip)内，可[校验和还原](archive084/#离线归档)。

[便携 GPU 测试](../tools/gpu_test/) · [多机记录](fusion081/results/MACHINES.md) · [新实验模板](TEMPLATE.md)

游戏实验开始前先查[已测录像和帧段](game_library/tested.csv)，按[查重说明](game_library/)跳过重复画面。新增录像或窗口随实验补登记，固定回归写明复测目的。

## v0.9.2 分档光流

感谢 lrylnx 提供 [Ranked Flow v6](ranked_flow_v6/)。[Windows 移植和离线蒸馏](ranked_flow_win/RESEARCH.md)后，标准档和平衡档采用固定打分与局部平滑，性能档保留局部平滑和新合成。参见 [2× 至 6× 实录、退步与耗时](ranked_flow_win/)。

[9 项与 13 项候选对照](rail_diagnostic092/rank_neighbors/)在 72 个固定实录窗口上复测标准档和平衡档。加入近邻向量后，梯度误差下降约 0.15%，整帧 RGB 误差略增，光流每批多用约 0.02 ms。保留原 9 项。

## v0.9.2 Windows D3D11 栏杆校正

感谢 [lrylnx 的 Metal 实验](film_line_flow/)。[Windows 移植与消融](film_line_flow_win/)后，采用无网络的[分区匹配和斜线保护](film_line_flow_win/bands/)。[标准档和平衡档](film_line_flow_win/bands/BALANCED.md)在 552 组 2× 对照中整帧误差均降低约 6.17%，其中 444 组含合成内容，108 组原始游戏画面未发生变化。[性能档](film_line_flow_win/bands/PERFORMANCE.md)出现严重退步，未接入。

[自然录像复测与双采样实验](rail092/)中，现版开关在九段录像的 4,500 张输出上没有像素差异。在现版上加入双采样后，两档框内平均误差均下降 0.094%，6× 贴栏窄条略有退步。保留 2× 研究记录，正式版维持原样。

[边缘栏杆与遮挡对照](rail_edges092/)及[候选覆盖、双轨迹和历史光流诊断](rail_diagnostic092/)分别记录局部收益与退步样本。实验方案均未接入 SDK。

## v0.9.1 微型AI 核心代码

[训练、蒸馏和 HLSL 推理](microai091/)单独保留 9 参数和 13 参数线性打分、57 参数网络及教师拟合代码。可以直接运行 NumPy 自检，使用原始采样缓存可核对五组权重和着色器打分函数。

## v0.9.1 固定权重跨游戏验证

[固定权重、外沿保护与三后端复测](transfer091/)用九款游戏拟合一次，再到另外十五款游戏上测试。相对同一网格，T600 上限幅线性和微型网络分别将全图误差降低 0.126% 和 0.118%。两者都没有进一步减少快转形变。外沿保护减少漏检，同时减弱平滑效果。附双卡逐帧记录、三接口计时和本地预览入口。

## v0.9.1 精简网络与运动限幅

[蒸馏训练、双卡计时和个人录屏复测](student091/)比较 43 种方案。同一固定网格上增加 13 参数线性打分后，九款游戏的中点高色度稳定边误差再降 8.03%，全图误差再降 0.077%。换成 57 参数网络，中点局部略好，长窗口全图略差。草地会被误判为稳定的彩色笔画。附可更换基准的报告、预览和跨倍率复测入口。

## v0.9.1 按游戏留出的实录训练

[九款游戏交叉验证、失败帧和自备录屏训练](holdout091/)按整款游戏隔离训练和评测。固定网格在 T600 上把 2× 真实相对轨迹误差降低 3.06%，6× 平均相对跳变降低 10.58%，每批五张多用 0.155 ms。实录彩字网络在九款游戏的高色度稳定边上都有改善，但会误判草地。平均两套线性系数可减轻误判，最慢的实测窗口仍多用 0.819 ms。附 D3D12、Vulkan 双卡抽查和可离线生成的交互报告。

## v0.9.1 微型网络与插帧合成

[遮挡、外沿、彩色笔画和训练试用](visibility091/)对比直接选取像素来源与学习回退强度。固定网格配合 37 参数外沿网络，T600 快速转镜邻点形变下降 2.28%，全图平方误差下降 0.41%。约 30 FPS 输入，D3D11 的 6× 每批五张在 T600 和 Radeon 上分别多用 0.158 和 0.303 ms。彩字网络对固定笔画的局部收益明显，真实中点外沿漏边仍有增加。另在 D3D12 和 Vulkan 抽测。正式版保持原样。

## v0.9.1 微型网络训练与光流校正

[训练、预览和离线复核](route091/)包含合成场景训练、直接从连续图片学习校正强度、轮廓保护、双卡计时及三后端抽测。快速转镜里，离线拟合的三个统一系数使邻点形变下降 3.36%，83 参数网络下降 3.28%，两者全图平方误差均略有增加。固定约 30 FPS 输入时，T600 上 6× 每批五张分别多用 0.138 和 0.144 ms。正式版保持原样。

## v0.9.1 局部运动重建与边界插值

[三组实验与离线复核](geometry091/)对照局部仿射、边界感知光流插值和自适应亚像素。快速转镜中，三点亚像素在 T600 和 Radeon 核显上的邻点形变分别下降 2.58% 和 2.53%。32 px 跨度的局部仿射开销较低，外沿漏检增加。边界方案的高倍率开销偏大。三组均未接入正式版。

## v0.9.1 运动轨迹与微型网络

[五组实验与离线复核](temporal091/)涵盖非线性轨迹、历史光流、自适应滤波、插帧时刻和微型网络。亚像素校正能减轻部分局部拉扯，线性打分与微型网络的收益接近。五组均未接入正式版。

## v0.9.1 运动匹配、合成与性能

[十组实验与离线复核](research091/)涵盖运动匹配、轨迹与遮挡、多时刻复用及跨后端测试。已知轨迹可以减轻合成场景的转镜抖动，实录中全屏校正仍会加重外沿误差。各方案均未接入正式版。

## v0.9.1 Android 与运动边界

| 主题 | 记录 | 当前选择 |
|---|---|---|
| [Android Vulkan](android/) | 模拟器、K80 真机基线、Mali 光流、档位画质、中点一致性与调用开销 | 已用于 [Android SDK](../native/android/)，默认推荐平衡档 |
| [运动边界与跨时刻轨迹](boundary091/) | 几何、时刻及组合方案，双 GPU 耗时，改善与退步截图 | 组合方案在 2× 的误差下降不足 0.04%，4× 和 6× 退步，未采用 |

在仓库根目录运行 `python experiments/verify091.py` 可校验以上两个归档、复算关键指标并核对录像登记。仅使用 Python 标准库，无需设备或游戏素材。

## v0.9.1 边缘修正与 HUD

[边缘修正、MC 快速运动与 HUD 保护](edge091/)收录 LSFG 3.1 对照、Edge V1～V4、透视与历史运动、输入帧率、锐化和自动 HUD 实验。源码采用 V4。1,750 张游戏生成帧中，边缘灰度 MAE 下降超过 0.5 的有 91 张，上升超过 0.5 的有 20 张。自动 HUD 对记分板有改善，仍会误判场景纹理，暂未接入。

## v0.9.0 相关实验结论

[微型 AI 合成后伪影修补](repair_ai/)在双卡共同的 162 批实录中，37 参数温和版降低约 0.26% 总平方误差。移动细线仍退步，6× 另增约 1.39 / 4.92 毫秒，暂缓。

[微型模型选择粗层搜索方向](coarse_ai/)在两张卡上复测 18 段录像。与固定补搜相比，积极模型仅多降低约 0.02～0.035 个百分点的总平方误差，保守模型仍有 6× 退步。暂缓，两种补搜均未接入 SDK。

## v0.8.4 相关实验结论

[2026-12-27 实验记录](archive084/)收录 8 组算法实验和分析、宿主接入数据及离线复核步骤。重点见[高倍率颜色跳变](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/color_jump)、[传统光流阶段复核](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/flow_review)与[成对合成复用](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/paired_reuse)。

- **HUD**　标准档、平衡档的 SDR 路径已采用[固定轮廓保护](../docs/benchmarks/hud084/)。[半透明面板](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/panel)内的背景错位仍未解决。
- **快速转头**　[跨场景复测](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/turn_scenes)覆盖 8 款游戏。局部修复在 2× 约九成输出不变，4× 有改善也有退步，暂缓。
- **运动估计**　[逐层诊断](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/level_trace)发现大偏差多从最粗两层开始。[粗层补搜](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/coarse_recheck)对少数急转有效，但[逐时刻复核](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/phase_trace)显示整批误差下降仍可能掩盖单帧错位，暂缓。
- **纹理匹配**　[小目标保护 outer](https://github.com/shiquc/Frayxel-Frame-Generation/blob/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/texture_local/TEST.md)在 43 段实录中使两卡总平方误差各下降约 0.15%。地图指针和气泡仍会失真，另测 GPU 耗时增加约 3%～5%，暂缓。

## 其他画面问题

[切镜误判保护](cut_guard/)暂缓。亮度相关性会被相同黑边误导，造成硬切漏判。

[突发画面异常](bursts/)记录连续镜头误触切镜、界面消失和短时特效的逐帧复查。

[局部发光、光束与爆炸](effects/)已分阶段复查。按原位置补亮会留下多余亮边，暂缓。

## 画面与遮挡

| 主题 | 状态 | 位置 |
| --- | --- | --- |
| [HUD 准星与文字](hud/) | 标准档已采用 | `hud` |
| [固定细线与运动投影](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/stroke) | 准星和部分文字改善，快捷栏仍破碎，核显部分场景超预算，暂缓 | 归档 · `stroke` |
| [半透明面板与背景运动](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/panel) | 边框破碎减轻，背景分离未胜过原位混合，移动纹理有退步 | 归档 · `panel` |
| [HUD 采样来源检查](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/donor) | 文字残影略减，半透明快捷栏改善有限，暂缓 | 归档 · `donor` |
| [HUD 局部轮廓保护](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/contour) | 准星和文字改善，透明格子仍会破碎，保留候选 | 归档 · `contour` |
| [D3D12 增强 HUD 拆分](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/hudparts) | 固定轮廓可轻量化，移动图标另测，透明背景未解决 | 归档 · `hudparts` |
| [HUD 运动纹理误保护](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/hud_motion) | v0.8.4 已采用四邻域检查，透明格子仍未改善 | 归档 · `hud_motion` |
| [转头时墙面破碎](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/wall_turn) | 快速转头时墙缝错位、门框破碎，两个版本均可复现 | 归档 · `wall_turn` |
| [粗层运动保留](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/coarse_keep) | 重查原候选能恢复部分墙缝，急转时仍有明显单帧退步 | 归档 · `coarse_keep` |
| [全局转镜估计](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/camera_turn) | 直接比对亮度图恢复部分墙缝，加速转头仍有错位，暂缓 | 归档 · `camera_turn` |
| [转头加速度补偿](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/turn_accel) | 部分门框错位减轻，历史转速有时预测反向，暂缓 | 归档 · `turn_accel` |
| [转头时局部匹配修复](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/turn_repair) | 保持原插帧时刻，改善薄墙缝，变速时仍会错位 | 归档 · `turn_repair` |
| [跨场景转头复测](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/turn_scenes) | 8 款游戏、10 段录像，2× 多数输出相同，4× 有局部改善和退步 | 归档 · `turn_scenes` |
| [固定 UI 和文字闪烁](ui_flicker/) | 标准档复现，[保护门槛与取样偏移对照](ui_flicker/DIAGNOSIS.md)改善断笔但损伤运动轮廓，暂缓 | `ui_flicker` |
| [动态血条、数字和面板](dynamic_ui/) | 诊断，暂不启用端点替换 | `dynamic_ui` |
| [自动识别动态文字和图标](dynamic_ui/auto/) | 暂缓，移动文字破碎 | `dynamic_ui/auto` |
| [遮挡边缘取色](visibility/) | 标准档已采用 | `visibility` |
| [遮挡候选筛选](occlusion/) | 对照 | `occlusion` |
| [手部形变](hand_motion/) | 待实拍验证 | `hand_motion` |
| [细小前景](thin/) | 暂缓 | `thin` |
| [局部异常保护](local_guard/) | 暂缓 | `local_guard` |
| [运动轨迹复核](trajectory/) | 暂缓 | `trajectory` |
| [运动覆盖率](coverage/) | 暂缓 | `coverage` |

## 运动估计与转镜

| 主题 | 状态 | 位置 |
| --- | --- | --- |
| [网格平移稳定性](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/grid_shift) | 双卡复现，运动边缘更敏感，最细层和粗层均有影响 | 归档 · `grid_shift` |
| [运动边界插值](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/edge_interp) | 正反向运动复核小幅改善部分轮廓，跨录像稳定性不足，暂缓 | 归档 · `edge_interp` |
| [最细层采样中心](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/grid_center) | 半像素偏移开销低，平移稳定性略降。保留原中心再补采效果有限，暂缓 | 归档 · `grid_center` |
| [逐层运动诊断](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/level_trace) | 大偏差多在最粗两层出现。细条运动补对后，合成仍可能找不到它 | 归档 · `level_trace` |
| [正向运动投影](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/forward_project) | 已知位移可找回细条，正式光流下收益集中于个别动作场景，暂缓 | 归档 · `forward_project` |
| [粗层自适应运动搜索](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/coarse_adapt) | 部分急转有改善，独立复测发现闪光和斜向重复纹理退步，暂缓 | 归档 · `coarse_adapt` |
| [粗层补搜复核](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/coarse_recheck) | 已压住已知闪光和斜栅栏退步，4× 个别插帧仍有明显误配，暂缓 | 归档 · `coarse_recheck` |
| [逐时刻采样诊断](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/phase_trace) | 急转时真实运动进度偏离匀速假设，部分误差在采样阶段已经出现，仅离线诊断 | 归档 · `phase_trace` |
| [纹理信息金字塔](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/texture_pyramid) | 在亮度匹配中加入局部明暗变化，十款实录总体小幅改善，仍有误配和额外开销 | 归档 · `texture_pyramid` |
| [亮度与纹理合并采样](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/texture_pack) | 复用半分辨率亮度能降低开销，画质收益略缩小，重复格子仍有退步 | 归档 · `texture_pack` |
| [纹理匹配跨录像复核](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/texture_check) | 31 组中 28 组误差下降，传送带和界面小目标仍有可复现退步 | 归档 · `texture_check` |
| [限制纹理参与运动选择](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/texture_margin) | 亮度代价接近时才允许纹理改变结果，部分退步缩小，实录整体收益也缩小 | 归档 · `texture_margin` |
| [局部重复纹理判断](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/texture_period) | 传送带退步减轻，主测总误差降低约 0.18%，地图指针和对话气泡仍有退步 | 归档 · `texture_period` |
| [小目标局部保护](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/texture_local) | 外围静止检查减少较大退步，整块气泡仍会失真，暂缓 | 归档 · `texture_local` |
| [历史光流](history/) | 暂缓 | `history` |
| [运动方向稳定性](direction/) | 暂缓 | `direction` |
| [人物与背景分层](layers/) | 暂缓 | `layers` |
| [运动可信度](confidence/) | 暂缓 | `confidence` |
| [前景运动复查](ownership/) | 暂缓 | `ownership` |
| [半分辨率边界](flow12/) | 诊断 | `flow12` |
| [双中心搜索](flow14/) | 对照 | `flow14` |
| [左右转镜](flow15/) | 对照 | `flow15` |
| [边缘光流](flow16/) | 对照 | `flow16` |
| [高速搜索与出入画](flow17/) | 对照 | `flow17` |
| [方向投票](flow18/) | 对照 | `flow18` |
| [快速横移](flow19/) | 标准档已采用 | `flow19` |
| [亮度近分时复核颜色](search_probe/COLOR.md) | 收益小，暂缓 | `search_probe` |
| [自适应远距离搜索](search_probe/AXIS.md) | 竖移有效，普通转镜有退步 | `search_probe` |
| [稀疏光流与搜索开销](sparse_budget/) | 简单区域少搜在 1080p 2× 小幅提速，困难区域加搜暂缓 | `sparse_budget` |
| [最细层光流候选筛选](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/sparse_candidates) | 循环外判断在两卡 1080p 2× 小幅提速，4× 收益不稳定 | 归档 · `sparse_candidates` |
| [中间层光流候选筛选](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/middle_screen) | 测试帧逐字节一致，T600 小幅提速，核显收益不稳定，暂缓 | 归档 · `middle_screen` |
| [运动分歧区域的差异化搜索](motion_regions/) | 补搜 8 处略有改善，部分场景开销偏高，暂缓 | `motion_regions` |
| [多运动分层与逐时刻取色](motion_bank/) | 局部亮边改善，第二层额外收益小，积极取色有退步，暂缓 | `motion_bank` |
| [微型运动选择器](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/tiny_choice) | 平方误差下降，1080p 轮廓与时序退步，暂缓 | 归档 · `tiny_choice` |

## 性能与后端

| 主题 | 状态 | 位置 |
| --- | --- | --- |
| [亮度存储与匹配精度](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/precision) | 混合亮度省时，局部有退步，保留默认精度 | 归档 · `precision` |
| [亮度金字塔分层存储](luma_layers/) | 最细两层使用 8 位在两卡均省时，保留为 SDR 候选 | `luma_layers` |
| [D3D12 与 Vulkan 分层亮度](native_luma/) | 两卡标准档 SDR 耗时均下降，个别帧有局部退步 | `native_luma` |
| [快速横移与亮度精度](pan_luma/) | 合并前两层计算的方案用于 v0.8.0 平衡档，重复纹理仍需验证 | `pan_luma` |
| [十款游戏标准与平衡档对照](showcase080/) | 640 批中 1 批平方误差增加超过 1%，两卡 4× 复测均省时 | `showcase080` |
| [性能档半分辨率亮度](half_luma/) | 最细两层使用 UNORM8 的方案用于 v0.8.1 实时性能档 | `half_luma` |
| [GPU 分块访问](fusion081/) | 暂缓 | `fusion081` |
| [D3D11 窗口呈现](presentation/) | 60 Hz 实测 | `presentation` |
| [HDR 窗口呈现](hdr_display/) | 两种格式已呈现，观感未评价 | `hdr_display` |
| [原生纹理与实时接口](native_sdr/) | 验证 | `native_sdr` |
| [CUDA 中点原型](cuda/) | 对照 | `cuda` |

## 训练与离线原型

| 主题 | 状态 | 位置 |
| --- | --- | --- |
| [二维位移修正](motion9/) | 暂缓 | `motion9` |
| [三帧监督](motion10/) | 对照 | `motion10` |
| [单侧取色模型](side11/) | 暂缓 | `side11` |
| [双向运动网络](midpoint47/) | 离线 | `midpoint47` |
| [稀疏匹配](sparse48/) | 离线 | `sparse48` |
| [教师模型蒸馏](teacher49/) | 离线 | `teacher49` |
