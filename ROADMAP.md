# Frayxel 开发路线

Windows 最新正式包为 [**v0.9.1**](packages/windows/)。SDK 负责运动估计和帧合成，宿主负责采集、调度与呈现。

## 后续版本计划

v0.9.1 已包含 SDR 画面边缘修正和[按需合成](docs/integration.md#按需合成)。[后续画质与性能实验](experiments/research091/)单独归档。

勾选表示源码已有实现且完成本机验证，正式发布以「已交付」与开发包为准。[接口与回退说明](docs/integration.md#版本与兼容性扩展)

### v0.8.2 · SDK 分发与诊断

- [x] 三后端 MSVC 默认静态运行库，保留动态运行库构建选项。检查发布 DLL 导入表及文件版本。
- [x] D3D11 内嵌着色器路径无需系统着色器编译器，外部 HLSL 保留可选支持。
- [x] 导出版本查询，增加平衡档能力标志，保留异常详情和设备移除原因。
- [x] 保持 ABI V2 的布局、枚举值及原有导出，用 v0.8.1 宿主验证。

### v0.8.3 · 宿主兼容性

- [x] D3D11 单线程设备即时上下文路径，验证宿主状态恢复。
- [x] D3D12 允许显式指定兼容的 TYPELESS 纹理视图，拒绝不兼容的格式。
- [x] D3D11 增加按尺寸和格式预热资源的可选接口，不推进帧历史。
- [x] D3D11 允许宿主跳过与外部查询重叠的计时区间。
- [x] D3D11 异步查询转场结果，按帧号关联，不在提交路径同步等待 GPU。

预热、单批跳过计时与转场回读本轮先在 D3D11 验证。D3D12、Vulkan 的预热和转场回读待评估命令录制、在途资源及显存预算。发布前仍需在实际宿主和不同显卡上复核。

#### 本地验证记录

Windows x64 Release，MSVC 19.43，Intel Arc B580。v0.8.2 通过 12 项 CTest，v0.8.3 加入三个 DLL 的文件版本与导出版本一致性测试后通过 15 项。两版均用 v0.8.1 的头文件和导入库构建实时测试宿主，分别替换 D3D11、D3D12、Vulkan DLL 后通过。三后端导入表未发现动态 VC++ 运行库，D3D11 也未直接导入系统着色器编译器。

- [D3D11 测试](tests/realtime.cpp)覆盖普通与单线程设备、跨尺寸预热保留历史、宿主着色器资源和图元拓扑恢复、跳过计时及黑白切镜回读。
- [D3D12 测试](tests/realtime_native.cpp)对照 RGBA8 有类型与 TYPELESS 纹理的固定倍率及指定时刻输出，检查不兼容格式被拒绝。其他 TYPELESS 类型族尚待逐项回读。
- 尚未验证无运行库的干净系统、第三方宿主实机接入和预热前后的帧耗时。以上结果不代表实际游戏性能提升。

### v0.8.4 · SDR 固定轮廓保护

- [x] 标准档和平衡档检查四邻域稳定性，减少运动背景对固定文字、图标和快捷栏边框的干扰。沿用现有合成调度。
- [x] 完成三后端[双卡实录与回归](docs/benchmarks/hud084/)，检查性能档、HDR、指定时刻、切镜和 Vulkan BGRA 直出。
- [ ] 后续复核半透明格子内部、移动标记和重复纹理，补测其他显卡与实际宿主。

### v0.8.x · 画质优化（保留方向）

- [ ] 复查快速横移和转镜时的残影、遮挡边缘撕裂及背景露出时的错误填色。
- [ ] 对照真实中间帧，检查手指、细小物体、准星和文字的局部变形，复用下方已有实验中的退步样本。
- [ ] 分别记录三档画质的典型帧、最差样本和 GPU 耗时中位数及 P95。确认画质收益后，再评估原生 FP16、带宽和显存优化。

### v0.9.0 · 按需合成

- [x] 分开双向光流估计与帧合成，宿主无需提供光流。
- [x] 每条流缓存一对原帧和光流，允许多次指定时刻。明确[纹理寿命、缓存失效和队列同步](docs/integration.md#缓存寿命和同步)。
- [x] 保留 V2 批量接口，完成[三后端双卡对照](docs/benchmarks/cache090/)，覆盖固定倍率、按需跳帧和补算。调度验证限于 SDK 请求，未测实际交换链呈现延迟。

### v0.9.1 · 画面边缘修正

- [x] 标准档和平衡档的 SDR 光流合成在外侧 80 像素内检查运动方向与邻域一致性，使用受限的亮度修正减轻转动时的轮廓断裂。短边小于 192 像素时跳过修正。
- [x] 发布 [Windows x64 完整包和三个单后端包](packages/windows/)。MSVC 19.43 Release 构建在 Intel Arc B580 上通过 15 项 CTest。三个后端均通过安装示例的导入库链接、动态加载和缺少 DLL 时的回退测试。

### v0.9.2 · 分档光流、栏杆校正与 HDR 边缘保护

- [x] Windows 三后端和 Linux Vulkan 的标准档、平衡档在全分辨率光流上使用分区匹配、斜线保护和候选排序。性能档跳过这三步。见[栏杆实验](experiments/film_line_flow_win/bands/BALANCED.md)和 [D3D11 SDR 实录](experiments/ranked_flow_win/)。
- [x] SDR、scRGB 和 HDR10 PQ 的三个档位都使用局部平滑与新合成。标准档和平衡档将固定轮廓保护及 v0.9.1 画面边缘修正扩展至 HDR。见[三后端对照和限制](experiments/ranked_flow_win/SYNC.md)。
- [ ] 补测原生游戏密集栏杆横移、闪烁、高速误匹配和真实 HDR 片源，复核原生 Linux 驱动和 Android 可选版本的真机功耗及帧耗时。

### v1.0.0 · 稳定接口

明确长期 ABI 兼容范围、能力探测和升级回退策略，完成三个后端的旧宿主、分发和运行验证后再发布。

## 已交付

| 版本 | 能力 | 验证 |
| --- | --- | --- |
| v0.9.1 | 三后端按需合成、SDR 固定轮廓保护和画面边缘修正 | [按需合成](docs/benchmarks/cache090/) · [固定轮廓](docs/benchmarks/hud084/) |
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

[测试方法](tests/) · [工具](tools/) · [Windows SDK 保留规则](packages/windows/) · [历次开发记录](https://github.com/shiquc/Frayxel-Frame-Generation/blob/91ec797f04bb5a6ba70c2068feae73624a7a5896/ROADMAP.md)
