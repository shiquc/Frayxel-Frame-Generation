# Frayxel HDR 显示测试

[下载 Windows x64 便携包](dist/Frayxel-HDR-Test-075-v1-win64.zip) · [使用说明](guide.txt) · [SDK 计算评测](../../docs/benchmarks/hdr/)

完整解压，在 Windows 显示设置中为目标屏开启 HDR。双击 Frayxel-HDR-Test.exe。每种格式显示约 10 秒，点选观感会提前进入下一项。完成后复制报告或发送同目录的 Frayxel-HDR-*.txt。

## 读报告

| 字段 | 验证内容 |
| --- | --- |
| 屏幕 | 活动输出的分辨率、刷新率、位深、色彩模式和系统报告的亮度。多屏用扩展模式。 |
| 离屏计算 | 正式算法 D3D11 标准档 2×。静止图逐字节一致，运动中点区别于两端，scRGB 线性 4 / 8 的中点为 6，PQ 码值 512 / 592 的中点为 559。 |
| HDR 呈现 | 输出处于 HDR，交换链接受指定色彩空间，测试前后的目标屏一致，DXGI 观察到插帧和原帧两类呈现记录。轮询可能漏采，观察数与提交数之差不能直接换算成掉帧。 |
| 肉眼观察 | 测试者点选的结果。未点选记录为未评价。目测异常即使计算和呈现通过也值得复查。 |

检测桌面显示状态依照 [Windows HDR 指南](https://learn.microsoft.com/en-us/windows/win32/direct3darticles/high-dynamic-range)。具备新接口时额外检查当前活动颜色模式。复制输出或状态冲突时跳过显示。工具不调整 HDR 开关，亮度标签表示输入信号。实际面板亮度、色差和高光映射需要专门的测量设备。

测试图以相同的线性 Rec.709 颜色生成两种编码，FP16 按 1.0 对应 80 cd/m² 换算，RGB10A2 转为 BT.2020 后按 ST 2084 编码。窗口通过 CheckColorSpaceSupport 和 SetColorSpace1 设置颜色空间，未主动设置 HDR10 静态元数据。仅测本工具生成的画面，不涵盖外部采集、视频解码、全屏独占、D3D12 或 Vulkan。

## 开发与复测

使用 MSVC、CMake、Windows SDK 10.0.26100 及 Python，在仓库根目录执行。工作目录放在仓库外。

~~~powershell
python -m tools.hdr_display.package ../.test-tmp/frayxel-hdr-display
~~~

脚本构建 v0.7.5 D3D11 引擎和静态运行库版测试程序。窗口、报告保存和复制逻辑与 GPU 对比工具共用 [runner](../common/runner.cpp)。

- 默认显示结果窗口。--batch 省略结果窗口，HDR 屏仍会出现测试图。--smoke 仅验证计算。--preview 只供开发检查交换链和交互，永远不计为 HDR 实屏通过。
- 退出码 0 表示已执行项目无错误，检查实屏结果必须看报告中的确认数。1 表示错误或呈现待确认，2 表示用户停止。
