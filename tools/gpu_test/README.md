# Frayxel GPU 对比工具

遇到 pixel mismatch 时改用[像素差异诊断包](dist/Frayxel-GPU-Diagnose-075-v1-win64.zip)。解压到新目录，双击 Frayxel-GPU-Diagnose.exe。请保留整份 Frayxel-Diag-*.txt，和性能报告分开存放。

[下载 Windows x64 便携包](dist/Frayxel-GPU-Test-075-v1-win64.zip)，完整解压后双击 Frayxel-GPU-Test.exe。工具会自动开始，完成后点击“复制全部结果”。使用条件与报告说明见[使用说明](guide.txt)。已测机型见[测试机记录](../../experiments/fusion081/results/MACHINES.md)。

此工具只对照当前的 D3D11 v0.7.5 和 [64×32 分块实验](../../experiments/fusion081/tile.hlsl)。两套 DLL 独立加载，使用同一个 D3D11 设备和即时上下文。引擎按原有配置编译为 Release，包含内置着色器和自动横移，静态链接 C++ 运行库。仅使用实时 V2 接口，未改 SDK 或安装流程。

## 输入与结果

使用程序内生成的固定测试图，背景和前景沿不同方向移动，画面中间保持固定准星。各档位都在单独的校验阶段比较 2×～6× 和五个非均匀输出时刻，逐行检查包括 alpha 在内的所有字节。写入实验版前将输出清为透明黑。另检查 2× 中点在静止、硬切时等于首帧，在运动时有变化。每个测试场景、每档共 20 张。每张显卡共 200 张。

正式计时不读回画面。每轮打乱固定倍率顺序，按轮交替先运行 A 和 B。每次用 A 帧重置历史再提交 B 帧，确认提交的帧号、掩码和时间戳匹配。报告中 P50 和 P95 分别对每批光流加合成的总时间求分位数，最后一列独立统计合成中位数。变化率为 (B / A − 1) × 100%。不主张将这组固定输入的绝对值与游戏实录或实际 FPS 混用。

每个程序实例生成独立的 UTF-8 文本。每张卡发生错误时记录错误并尝试下一张卡。用户提前停止时保留已完成的行。报告与剪贴板均不包含系统用户名和路径。没有自动上传。

## 汇总多台电脑

收齐 TXT 后在仓库根目录运行。可传入单个文件、多个文件或只放报告的目录。每张卡独立统计，负值表示分块版耗时下降。

~~~powershell
python -m tools.gpu_test.summary experiments/fusion081/results/reports
python -m tools.gpu_test.summary experiments/fusion081/results/reports --detail --csv ../gpu-summary.csv
~~~

默认列出 24 组运动和 4 组硬切的变化率中位数。变化率取日志显示值，±0.0% 计为持平。加 --detail 按分辨率和档位展开运动场景。仅接受完整通过的 v1 日志，快速自检、漏组和重复组会报错。CSV 只写新文件。

## 定位像素差异

诊断包沿用原工具的两个 DLL、固定输入和校验顺序，跳过性能计时。严格按 RGBA8 比较，有差异时继续检查其余组。首轮差异按输出张数统计，复测波动按批次组统计。

- 1080p 运动 3× 的两档必查，其他组首轮有差异时也复测。两版各运行五次，首轮使用原工具的清空策略，随后四轮交替 A/B 顺序。前两轮复测预清透明黑，后两轮预清透明洋红，检查未覆盖写入。若 A/A 或 B/B 非零，优先排查同版本输出为何变化。
- 固定 3× 的两个时刻为 1/3 和 2/3。通过 outputMask 单独请求各槽位，可绕开成对合成。若单槽 A/B 一致，且只有 B 整批偏离单槽，优先检查分块合成。自定义时刻只做整批复测。
- RGB 均误差为三通道绝对差总和除以宽 × 高 × 3。单个码值差也会报告，不能只凭大小判定来源。

[详细说明](diagnose.txt) · [原始异常](../../experiments/fusion081/results/failures/05-arc-b580.txt) · [诊断记录](../../experiments/fusion081/results/diagnostics/)

## precise 对照实验

[下载 Windows x64 实验包](dist/Frayxel-GPU-Precise-075-v1-win64.zip)，解压到新目录，双击 Frayxel-GPU-Precise.exe。保留完整的 Frayxel-Precise-*.txt。显示“发现差异”也会完成测试。

A、B 沿用测速包 v1 的原版和分块版。C、D 分别在两版的标准档 SDR 成对合成中给 start、next 和 q 加 precise。先看 A/B 能否复现，再看 C/D 是否收敛。即使 C/D 一致，也要看 A/C、A/D 是否仍与原版相同。运动标准档另测 3× 和 6× 的耗时，详见[实验说明](precise.txt)。实验仅在临时目录生成着色器，不更改 SDK。

## 开发者复现

从仓库根目录运行。构建机需要 MSVC、Windows SDK、CMake 和 Python，测试电脑只需要完整解压包。$work 设为仓库外的测试目录。

~~~powershell
python -m tools.gpu_test.package $work
python -m tools.gpu_test.package $work --diagnose
python -m tools.gpu_test.package $work --precise
~~~

打包脚本默认重新构建 A 与 B。仅修改窗口或说明时，可在确认两套 DLL 与当前源码对应后追加 --reuse-engines。压缩包内的两个 DLL 为此实验专用，不要单独替换或加入正式开发包。

GUI 默认自动运行。--batch 无窗口执行完整测试，--smoke 仅跑奇数尺寸快速自检。退出码 0 表示全部通过，1 表示执行错误，2 表示用户停止，诊断版和 precise 实验版另用 3 表示完成但检出差异。

--diagnose 从 dist 内原始测速包提取并核对两个引擎的 SHA-256。诊断包和测速包均由[公共窗口](../common/runner.cpp)保存报告。
