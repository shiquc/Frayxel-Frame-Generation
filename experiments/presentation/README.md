# D3D11 窗口呈现

**1080p、60 Hz 短测**　标准档 2× 两轮共 960 帧均能匹配到连续的刷新记录。6× 标准档三轮分别有 10、0、5 次间隔延长到约 33 ms。首轮另有 2 个提交 ID 缺失。需要结合宿主队列和实际采集节奏判断原因。

[测试记录](TEST.md) · [汇总](results/summary.csv) · [逐帧记录](results/raw/) · [复现工具](../../tools/presentation/) · [统计测试](../../tests/test_presentation.py)
