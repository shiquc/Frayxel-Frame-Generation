# 通用工具

| 用途 | 入口 | 运行环境 |
| --- | --- | --- |
| 对比三后端标准档 SDR 两层 8 位亮度 | [分层亮度便携测试](luma_test/) | Windows x64，解压双击 |
| 在多台电脑对比原版和分块版 | [便携 GPU 测试](gpu_test/) | Windows x64，解压双击 |
| 排查 pixel mismatch，复查单槽和整批输出 | [像素差异诊断](gpu_test/README.md#定位像素差异) | Windows x64，解压双击 |
| 验证 scRGB 和 HDR10 插帧、显示状态与实际呈现 | [便携 HDR 测试](hdr_display/) | Windows x64，解压双击 |
| 汇总多份 TXT，分开看运动与硬切 | [报告汇总](gpu_test/summary.py) · [示例报告](../experiments/fusion081/results/reports/) | Python 标准库 |
| 检查 SDK 清单、清理旧版 | [保留规则](../packages/windows/) · [脚本](sdk_packages.py) | Python 标准库、Git |
| 核对帧间隔和原帧等待时间 | [D3D11 窗口呈现](presentation/) | Windows x64、MSVC、Python |

在仓库根目录运行。用自己的报告时，把目录换成存放测试 TXT 的文件夹。

~~~powershell
python -m tools.gpu_test.summary experiments/fusion081/results/reports
python -m tools.gpu_test.summary experiments/fusion081/results/reports --detail --csv ../gpu-summary.csv
python -m tools.sdk_packages
~~~

工具代码放在这里，某次实验的输入、结果和结论分别留在对应的[实验目录](../experiments/)。便携程序不需要安装 Python。
