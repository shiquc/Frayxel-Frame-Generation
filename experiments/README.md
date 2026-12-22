# 实验目录

按主题进入实验。每页先看结论，再打开测试步骤和数据。正式功能按[版本实测](../docs/benchmarks/)核对。

[便携 GPU 测试](../tools/gpu_test/) · [多机记录](fusion081/results/MACHINES.md) · [新实验模板](TEMPLATE.md)

游戏实验开始前先查[已测录像和帧段](game_library/tested.csv)，按[查重说明](game_library/)跳过重复画面。新增录像或窗口随实验补登记，固定回归写明复测目的。

[切镜误判保护](cut_guard/)暂缓。亮度相关性会被相同黑边误导，造成硬切漏判。

[突发画面异常](bursts/)记录连续镜头误触切镜、界面消失和短时特效的逐帧复查。

## 画面与遮挡

| 主题 | 状态 | 目录 |
| --- | --- | --- |
| [HUD 准星与文字](hud/) | 标准档已采用 | `hud` |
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

| 主题 | 状态 | 目录 |
| --- | --- | --- |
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

## 性能与后端

| 主题 | 状态 | 目录 |
| --- | --- | --- |
| [GPU 分块访问](fusion081/) | 暂缓 | `fusion081` |
| [D3D11 窗口呈现](presentation/) | 60 Hz 实测 | `presentation` |
| [HDR 窗口呈现](hdr_display/) | 两种格式已呈现，观感未评价 | `hdr_display` |
| [原生纹理与实时接口](native_sdr/) | 验证 | `native_sdr` |
| [CUDA 中点原型](cuda/) | 对照 | `cuda` |

## 训练与离线原型

| 主题 | 状态 | 目录 |
| --- | --- | --- |
| [二维位移修正](motion9/) | 暂缓 | `motion9` |
| [三帧监督](motion10/) | 对照 | `motion10` |
| [单侧取色模型](side11/) | 暂缓 | `side11` |
| [双向运动网络](midpoint47/) | 离线 | `midpoint47` |
| [稀疏匹配](sparse48/) | 离线 | `sparse48` |
| [教师模型蒸馏](teacher49/) | 离线 | `teacher49` |
