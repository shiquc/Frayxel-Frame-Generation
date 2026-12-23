# 分层亮度便携测试

Windows x64。完整解压后双击 Frayxel-Luma-Test.exe，发回生成的 Frayxel-Luma-*.txt。[使用说明](guide.txt) · [D3D11 实验](../../experiments/luma_layers/) · [D3D12 与 Vulkan 实验](../../experiments/native_luma/)

## 测试内容

- Lite 使用 3 个程序生成场景，包含横移、前后景交错、细线和固定界面。Replay 添加 7 组登记实录窗口，取 17、1、19、14、2、3、7 号从第 380 帧起的连续 5 帧。实录版只在本地生成，供自有设备使用。两个包任选一个。
- 原版和实验版均由 v0.7.5 源码和原着色器包编译，静态链接 C++ 运行库。D3D11 实验版显式指定两层混合模式，另两个后端使用独立的两层实验构建。仅标准档 SDR 做计时。图形驱动需支持相应接口。
- DXGI 和 Vulkan 分别枚举，过滤软件设备。每卡每后端以相同输入在同一队列按实验、原版、原版、实验交错提交。每次先预热 8 批，再各测 20 批。GPU 时间戳覆盖一对输入的光流和所有中间帧，排除文件、传输、回读和显示。2× 和 4× 分开测。负值表示实验版省时。汇总取各场景配对变化率中位数。
- 原版单独回读，实验版取配对计时末批输出。首个场景的两个倍率另对实验版独立重算，要求逐字节一致。每批记录全图 RGB 平方误差和绝对误差、参考图绿色通道左上两方向差值绝对值之和至少 32 的像素上的 RGB 绝对误差、变化字节数和两版输出摘要。该边缘指标与研究脚本的运动边缘指标定义不同。
- 分别运行两版原有 V2 测试，覆盖 2×～6×、不同输出掩码、非均匀时刻、重置、切镜、尺寸变化等。另对 641×359、4× 的性能档和两种 HDR 格式做回读一致性检查。HDR 使用合成纹理。便携测试没有重做 26 段回归、连续 121 帧回放、长时间负载和 HDR 显示验证。
- 每个子程序限时 120 秒。缺少后端或检测异常时保留错误与已完成的结果。控制台默认结束后等待回车，脚本可追加 --batch。主程序使用系统 .NET Framework，启动时校验引擎和样本文件，报告不含输入输出画面。运行编号随机生成，不能作为电脑唯一标识。

## 汇总

在仓库根目录运行，支持单个 TXT、多个文件或报告目录。相同内容的文件自动去重，不同次运行分开列。先按构建编号和设备驱动核对来源，再分开看实录与合成、后端及倍率。部分完成的报告保留状态，不纳入完整结果的结论。

```powershell
python -m tools.luma_test.summary experiments/native_luma/reports
python -m tools.luma_test.summary experiments/native_luma/reports --csv ../luma-summary.csv
```

报告用制表符分隔。DEVICE 行依次记录后端、该后端的枚举序号、厂商和设备代码、驱动、型号。Vulkan 驱动为原始整数。TIMES 行保存预热后 40 个 GPU 毫秒数，ROW 字段见报告开头的 FIELDS。PARITY 行为原版与实验版输出的 SHA-256。每次收到报告，保留完整 TXT 和独立运行编号。没有可靠依据时不把同型号的多次运行当成不同电脑。

## 开发机打包

需 Windows x64、MSVC、CMake、.NET Framework 编译器及项目的 Python 环境。$tmp 为本地素材目录，$rel 为同版 Release 目录，含着色器、原生测试程序及相邻的 CMake 缓存。$layers、$variant 为已有的两套实验构建目录。仅在没有构建时执行前两行。$box 是新的仓库外目录，压缩包和实录不进仓库。

```powershell
python -m experiments.luma_layers.build $layers $rel
python -m experiments.native_luma.build $variant $rel
python -m tools.luma_test.build "$box/build" $rel $layers $variant
python -m tools.luma_test.samples $tmp $box
python -m tools.luma_test.package $box
```

原测试机上的实录版可用 `python -m tools.luma_test.verify_reference 报告路径` 逐批核对历史全图绝对误差并检查平方误差差值。其他电脑的结果应当与本机相同后端的原版对比。
