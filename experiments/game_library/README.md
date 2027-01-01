# 游戏录像与查重

[栏杆校正复测](../rail092/)复用六条已知录像，核对现版开关差异和双采样效果。已在 `other_start+n` 登记九段自然场景、四段补充场景及 showcase-6 的长扫描。长扫描覆盖其中一段自然场景，单独统计。

[固定权重跨游戏验证](../transfer091/)复测 18 段既有短片各两个七帧窗口，起点来自 `local_guard4` 的 median 和 peak。36 个窗口中的 4 个已有完整记录，另外 32 个已在 `other_start+n` 补记为起点加 6。此前的 `scan4_start_last_stride` 扫描覆盖了这些画面。没有新增录像。

[运动匹配与合成实验](../research091/)复测 12 段已知录像的 30 个七帧窗口。20 个已有完整记录，2 个包含在更长的窗口内，另 8 个由多个既有区间覆盖，已在 `other_start+n` 补记为起点加 6。没有新增录像或未测帧。

[已测清单](tested.csv)合并 53 段录像，其中 10 段为[三档发布后的游戏实测](../showcase080/)，编号为 showcase-0 至 showcase-9。[跨场景转头复测](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/turn_scenes)另登记 6 段，编号以 turn- 开头。[粗层补搜复测](https://github.com/shiquc/Frayxel-Frame-Generation/tree/2dbce7146edf89d2ad8f5aea45c6c13de33b2b4f/experiments/coarse_adapt)新增 8 段，编号以 adapt- 开头，另在 10 段已登记录像中补记新窗口。另有 3 段 [Ottoro Labs 的 Minecraft 实录](https://huggingface.co/datasets/ottorolabs/ottoro-action-telemetry-minecraft)用于本地非商业评测（CC BY-NC 4.0），帧段见 other_start+n，+1 表示相邻帧。原 26 段包含早期 8 段、下方补充集 13 段、OpenRA 三段和 Factorio 两段。不同录像分行，游戏相同也保留各自指纹。先查文件，再对照游戏名和画面。新实验优先换镜头，已有片段只做有明确目的的回归。

~~~powershell
python -m experiments.game_library.seen $clips
python -m experiments.game_library.seen "$clips/5.mp4" --span 220 224
~~~

目录递归查 MP4 和 H.264 裸流，也可指定单文件。KNOWN 表示已登记，改名仍可认出。指定首尾帧时，EXACT、OVERLAP、USED_FRAME 分别表示相同窗口、窗口交叠、用过其中的单帧。KNOWN_CLIP_UNCONFIRMED_RANGE 表示已知录像但区间不确定。UNLISTED_HASH 仍需排除重编码或重新剪辑的旧画面。

帧号从 0 起，含首尾。新增测试同步更新清单，场景、结论及数据放在各自实验页。

v0.9.2 [分档光流](../ranked_flow_win/)在 22 个源文件中补记 70 段 25 帧的主测试和 21 段 13 帧的额外抽样。见[帧段清单](../ranked_flow_win/clips.csv)。各倍率、不同起点和正式 DLL 的对照复用这些帧段，未重复登记。

v0.9.1 在 24 段已知录像的 other_start+n 中补记了 [运动边界](../boundary091/) 的 48 个 13 帧窗口和 [Android](../android/v0.9.1/) 的 18 个 33 帧窗口。另登记 MC PvP 的 17 帧窗口。地平线 5、原神的 17 帧性能复测范围已包含在对应的 33 帧窗口内。部分窗口重叠，不能作为互相独立的新样本。+12、+16、+32 分别表示首尾差 12、16、32 帧。

- scan4_start_last_stride 是[突发扫描](../bursts/results/metrics.csv)的首起点、末起点、步长，每组终点为起点加 4。selected4_starts 是 [31 组专项](windows.csv)的起点。
- other_start+n 记录[倍率复查](../bursts/results/verify.csv)和旧实验结果中可还原的窗口，220+4 表示 220 至 224。legacy_mid 仅登记旧质量报告的目标帧，历史记录可能不全，未列出不能视为没测过。
- cut_guard 记录[切镜对照](../cut_guard/)的复测窗口或单帧来源。旧片代号 gow、spider、skyrim、football、stranger、hunter、wwe、kena 分别对应 17、1、19、14、2、3、7、21。
- local_guard4 记录[局部异常保护](../local_guard/)复用的中位窗口和峰值窗口起点，终点为起点加 4。
- dynamic_ui4_start 和 auto_ui4_start 分别记录[已知区域对照](../dynamic_ui/)和[自动识别实验](../dynamic_ui/auto/)的 4× 回归起点，终点为起点加 4。
- natural_ui4_starts 为[普通游戏实录](../dynamic_ui/auto/NATURAL.md)的 4× 固定抽样起点，ui_event2_4_starts 为额外复查自然变化的起点，分别测 2× 和 4×。
- [局部发光和爆炸](../effects/cases.csv)复用 scan4 已登记窗口，按起点列出取色诊断与普通运动对照的区域，未新增录像或帧段。
- [亮度分层复测](../luma_layers/)为早期 8 段各补登记起点 137、380、525 的 2× 和 4× 窗口，见 other_start+n。同一起点的两种倍率共享部分原帧。
- [横移与亮度精度](../pan_luma/)对 26 段录像筛查 1612 个输入窗口，实际插帧 652 批，含 70 个相邻窗口。此前清单没有同起点同倍率记录的 395 批已补入 other_start+n。仅做运动筛选的区间见[扫描记录](../pan_luma/results/scan.csv)。
- ui_flicker_start_end 为[固定 UI 闪烁](../ui_flicker/)连续区间，含首尾。2×～6× 分别从首帧起按倍率步进，前后批共享一帧。
- 查重同时读取 [HDR 视频清单](../hdr_display/clips.csv)，其中两段非游戏视频按完整播放窗口登记，不计入 26 段游戏录像。

## 游戏录像补充集 · 2026-12-21

[GameScope 公开展示页](https://rajeshsureddi.github.io/GameScope/)的 13 段压缩录像共 5,099 帧，约 130 秒。仅作本地评测，原片不入库、不用于训练。包含第二段《蜘蛛侠》，没有把同一游戏的不同录像计作新游戏。未核实引擎原生帧率或是否存在后期处理。

[来源链接](sources.csv) · [原片参数及 SHA-256](inventory.csv) · [T600 每组结果](windows.csv) · [AMD 核显每组结果](windows-amd.csv)

## 自适应方向复测

D3D11 标准档 SDR RGBA8，v0.7.5 对照[保留原横移的 guard](../search_probe/AXIS.md)。使用上轮 DLL，未调参数。两卡各测 31 组 4×，每组用首尾生成三张与录像中间帧比较。按 RGB 平方误差统计，两卡均为 2 组改善、1 组退步、28 组指标持平。

| 组别（起点从 0 计） | T600 平方误差变化 | AMD 1638 平方误差变化 |
| --- | ---: | ---: |
| War Robots 50 | −10.718% | −10.719% |
| Call of Duty Mobile 150 | −0.320% | −0.301% |
| Terraria 480 | +2.582% | +2.739% |
| 全部 31 组累计 | −0.564% | −0.562% |

总收益集中在 War Robots 这一个窗口，该窗口多余轮廓仍增加 4.23% / 2.99%。Terraria 的多余轮廓增加 38.51% / 39.24%。全组多余轮廓增加 0.66% / 0.49%，遗漏轮廓减少 0.30% / 0.41%，运动边缘帧间误差减少 0.14% / 0.13%。按[同一评分方法](../search_probe/README.md)先累加再算变化，组间分辨率不同，大画面和高误差镜头权重更大。保留为回归样本，暂不合入。未计时。

## 选帧

按原方向连续解码，每 5 帧一组，不重叠。将长边缩至 384 计算四次相邻灰度平均绝对差，最小值至少 1，最大值小于 65 且小于最小值的四倍。筛得 453 组。此规则仅初筛，不保证排除所有切镜或重复画面。The Sims 3 无合格组，保留原片，未计入对照。

每段最多三个起点，间隔至少 20 帧。先取有至少 20 个特征点支持且纵向位移绝对值至少 8 个原图像素的最大纵移窗口，再取灰度变化最大、起点最接近片段中间的剩余窗口。dx、dy 是首尾稀疏特征位移中位数，support 为缩小图上与中位位移相距不足 4 像素的点数。vertical 仅为筛选理由，可能来自局部物体运动。测评长边最多 1920，保持宽高比，保留竖屏。

## 复用

Windows 下从仓库根目录运行。$clips 和 $out 取仓库外目录，$engines 为[搜索实验构建目录](../search_probe/README.md)，包含 base 和 guard 的 DLL 及同名着色器。restore 检查已有文件，缺失时才下载。直接复测固定窗口只需要前两行。最后两行用于重新选帧及生成清单。

~~~powershell
python -m experiments.game_library.restore $clips
python -m experiments.game_library.replay $clips $engines 0 "$out/replay.csv"
python -m experiments.game_library.check $clips $engines "$out/scores" --adapter 1
python -m experiments.game_library.collect $clips "$out/scores" $out
~~~
