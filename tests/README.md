# 回归测试

| 目的 | 入口 |
| --- | --- |
| 验证实时接口 | [D3D11](realtime.cpp) · [D3D12 和 Vulkan](realtime_native.cpp) · [非等距时刻](phase_cases.h) |
| 验证安装与示例 | [SDK 安装测试](sdk_install.ps1) · [接入示例](../samples/) |
| 核对图像算法 | [HUD](test_hud.py) · [遮挡](test_visibility.py) · [运动分层](test_confidence.py) |
| 对照 GPU 性能 | [原生计时](realtime_bench.cpp) · [多机便携工具](../tools/gpu_test/) |
| 复查历史数据 | [实验目录](../experiments/) · [版本评测](../docs/benchmarks/) |

## 三后端

在 Windows x64 上安装 MSVC、Windows SDK、CMake、Vulkan SDK 和支持 SPIR-V 的 DXC。在仓库根目录执行。只测 D3D11 时可去掉第一行的原生后端开关。

~~~powershell
cmake -S . -B build/native -A x64 -DFRAYXEL_NATIVE_SDR=ON
cmake --build build/native --config Release --parallel
ctest --test-dir build/native -C Release --output-on-failure
~~~

三后端实时用例使用 [409×223 的移动 HDR 纹理](hdr_motion.h)，覆盖 scRGB 负值、高光、HDR10 PQ、三档 2×～6× 和缓存合成。开关对照和计时见[同步验证](../experiments/ranked_flow_win/SYNC.md)。

`edge_precision` 在 D3D11 上直接执行[边界判断测试](edge_precision.hlsl)，覆盖四边的投影舍入、长轨迹选择和静止颜色保护。另见[双卡三后端复测与耗时](../experiments/edge_precision/)。

## Python

~~~powershell
python -m unittest tests.test_tools
python -m pip install -r requirements.txt
python -m unittest discover -s tests
~~~

工具测试只用标准库。部分图像测试还需 GPU、探针或本地对照素材，具体条件见各用例。原始录像、生成帧和临时 DLL 留在仓库外。
