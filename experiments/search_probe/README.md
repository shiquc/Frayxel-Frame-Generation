# v0.7.5 光流搜索对照

2026-12-21 · [颜色复核](COLOR.md)暂缓。[自适应方向](AXIS.md)保留实验，默认仍用已有的快速横移。两个方向单独与原版比较，未叠加。

Windows x64，D3D11 Release，标准档 SDR RGBA8，自动横移开启。适配器 1 为 NVIDIA T600 Laptop，0 为 AMD Radeon 1638 核显。只在外部临时副本编译。每轮先查硬切、奇数尺寸、连续与单批输出、2× 和 3× 与 6× 的相同时刻。两卡均通过。

## 数据

[首轮 CSV](results/)中 base 为原版，color 为颜色复核，axis 为直接选方向。[保护版 CSV](results/guard/)另行对照 base 和 guard。文件名后缀是适配器编号。每个比较按同一张卡、同一批输入配对。

- games 沿用[轨迹实验](../trajectory/TEST.md)的 7 段游戏录像，每卡 25 批（1080p 2×～4×，部分 4K 2×），另有 18 批连续片段（1080p 3×）。43 批基线指标均与旧记录一致。两组存在重叠，分开统计。
- rotation 另测 13 个 1080p 4× 窗口。输入和参考一起顺时针旋转 90° 后再测，尺寸随之对调。每版均与同方向的基线比较。旋转测试不能代表原生竖向运镜。
- sse 为 RGB 平方误差总和，extra、missing 为多余和遗漏的轮廓像素数，temporal 为运动边缘相邻帧残差变化的绝对值总和。先在各组累加再算相对变化，负值表示下降。录像中间帧只参与评分。指标无法直接换算成观感。
- timing 在《战神》《蜘蛛侠》各测 1080p 2×、4× 和 4K 2×。active 另测合成平移 1080p 4×。每项预热 6 轮、计时 24 轮，轮换运行顺序。每批 GPU 光流加合成时间以 ms 记录，先按场景求 P50、P95，再对相对变化取中位数。未计采集、显示或读回，未锁频。

## 复现

从仓库根目录执行。$work 指向仓库外空目录，$release 包含 v0.7.5 原版 frayxel_gpu.dll 与匹配的 midpoint.hlsl，$clips 指向[录像清单](../history/evaluate.py)的本地根目录。汇总已存结果可直接运行最后一行。

~~~powershell
python -m experiments.search_probe.build $work $release base color axis guard
python -m experiments.search_probe.check $work $clips --tests games objects hand pans timing
python -m experiments.search_probe.check $work $clips --tests chroma rotation
python -m experiments.search_probe.check $work $clips --tests active
python -m experiments.search_probe.check $work $clips --guard --tests rotation games pans timing active
python -m experiments.search_probe.report experiments/search_probe/results
~~~
