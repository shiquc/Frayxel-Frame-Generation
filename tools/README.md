# 通用工具

| 用途 | 入口 | 运行环境 |
| --- | --- | --- |
| 在多台电脑对比原版和分块版 | [便携 GPU 测试](gpu_test/) | Windows x64，解压双击 |
| 汇总多份 TXT，分开看运动与硬切 | [报告汇总](gpu_test/summary.py) · [示例报告](../experiments/fusion081/results/reports/) | Python 标准库 |
| 检查 SDK 清单、清理旧版 | [保留规则](../packages/) · [脚本](sdk_packages.py) | Python 标准库、Git |

在仓库根目录运行。用自己的报告时，把目录换成存放测试 TXT 的文件夹。

~~~powershell
python -m tools.gpu_test.summary experiments/fusion081/results/reports
python -m tools.gpu_test.summary experiments/fusion081/results/reports --detail --csv ../gpu-summary.csv
python -m tools.sdk_packages
~~~

工具代码放在这里，某次实验的输入、结果和结论分别留在对应的[实验目录](../experiments/)。便携程序不需要安装 Python。
