# v0.7.0-dev16 · 3× 快速转镜的边缘光流

[评测数据](results/) · [实验代码](../../../experiments/flow16/) · [方案取舍与后续计划](../../../ROADMAP.md#快速转镜实验的取舍)

**保留 dev13 正式 SDK，D3D11 轻量候选 grid 供实机对照。** 本轮聚焦左右转镜。1080p 合成匀速转镜中，两档运动边缘时序误差下降约 7%。快速往返下降 2%～3%，慢速摆动保持原输出。没有来自反馈者的实机录像，也没有对比产品的同场景输出。

## 取舍

[构建脚本](../../../experiments/flow16/build.py)在临时源码副本中把 [dev15](../rotation/README.md) 的转镜拟合移到最后一级光流搜索之前。3× 对满足尺寸要求的输入多调度一个 16×16 线程组，采样上一级网格中间一半宽、80% 高的区域。按主方向与两轮残差筛选光流点，至少 128 个点支持时才接受模型。

[新增搜索](../../../experiments/flow16/edge.hlsl)仅在估计转角约 4° 以上、距中心超过画面宽度 20%、原匹配代价偏高时尝试一个投影位移。新位置需在画面内，匹配代价需有明确优势。两个方向分开评分，未额外计算逐格往返误差。两个中间时刻复用同一张双向网格。grid 沿用 dev13 合成，不增加逐像素轨迹修正。

另测了叠加逐像素修正的 guard。它用双向位移之和判断局部运动是否符合镜头转动。T600 上慢速摆动的时序误差降了 4.55% / 4.28%，但 AMD 的 −3° 测试中，与背景同向运动的独立纹理块 PSNR 相对 dev13 下降 12.83 / 6.10 dB。该测试使用高频刚性纹理和整数平移，不能代表实际手部。考虑到前景保护，暂不采用 guard。

## 画质

NVIDIA T600 Laptop GPU，D3D11，3×。每行按运动边缘像素数汇总进入、内部和退出三步的 RGB 相邻残差绝对值，越低越好。PSNR 变化按两张生成帧的全图累计平方误差计算。每项按标准档 / 性能档排列。

| 场景 | 组数 | dev13 MAE | grid MAE | ΔPSNR（dB） |
| --- | ---: | ---: | ---: | ---: |
| 匀速转镜 | 12 | 10.632 / 10.864 | 9.895 / 10.110 | +0.974 / +0.951 |
| 转镜叠加前景和准星 | 12 | 12.337 / 12.642 | 11.713 / 12.104 | +0.700 / +0.561 |
| 快速左右摆动 | 24 | 30.427 / 30.087 | 29.656 / 29.465 | +0.332 / +0.287 |
| 原速左右摆动 | 24 | 14.332 / 14.516 | 14.332 / 14.516 | 0 / 0 |
| 纯平移与独立前景 | 12 + 3 | 与 grid 相同 | 逐像素相同 | 0 / 0 |
| 15 段已有连续素材 | 380 | 12.993 / 13.540 | 12.993 / 13.540 | 0 / 0 |

合成测试为 1920×1080。原速沿用 dev15 的 72 帧周期。新增快速摆动使用两组新种子、85° 和 95° 水平视场角，正弦振幅 12°，36 帧周期，最大帧对转角约 6.2°。快速摆动的 24 组中有 12 组生成图变化，4 组反向窗口均无改善。连续素材没有触发改变输出的修正，不能据此判断实机转镜表现。

## 光流与前景

[独立几何测试](../../../experiments/flow16/check.py)取 80°、90°、100° 三种水平视场角，每种测 +1°、−3°、+5°、−6°、+6°。使用带竖线的随机纹理。左右各 12.5% 宽的区域中，统计正反向均可见、对应点离边界超过 8 像素的网格中心。下表为位移误差超过 2 像素的比例，按两方向合计网格数汇总。不同于生成帧画质和帧率。

| T600 | dev13 两侧 | grid 两侧 | 中间 25% 宽，两版 | 横穿左侧的前景区域 ΔPSNR |
| --- | ---: | ---: | ---: | ---: |
| 标准档 | 48.23% | 8.58% | 0.09% | +0.039 dB |
| 性能档 | 48.90% | 13.55% | 0.50% | −0.064 dB |

前景测试在同一背景加独立纹理块，仅在每个生成时刻的真实物体范围计分。性能档 −6° 子组仍下降 0.429 dB。慢转 1°、−3° 两组与 dev13 相同。后续优先检查出入画区域的单侧取色与前景遮挡。

## 成本与验证

使用独立运行版 DLL，对 1080p RGBA8 输入预热 6 轮，按轮次交替先后顺序，各测 48 轮。3° 转镜、6° 转镜、带前景转镜、平移、独立前景共 240 次。每对输入的 GPU 光流与合成之和，单位 ms，不含上传、读回和呈现。小幅负值按测量波动处理。

| GPU | 档位 | dev13 P50 / P95 | grid P50 / P95 | P50 变化 |
| --- | --- | ---: | ---: | ---: |
| T600 Laptop | 标准 | 2.470 / 2.676 | 2.514 / 2.726 | +1.78% |
| T600 Laptop | 性能 | 1.569 / 1.620 | 1.581 / 1.619 | +0.76% |
| AMD Radeon Graphics | 标准 | 5.270 / 5.940 | 5.248 / 5.997 | −0.43% |
| AMD Radeon Graphics | 性能 | 3.286 / 3.493 | 3.301 / 3.511 | +0.47% |

5 项原生测试通过。两张显卡均通过 [dev16 测试](../../../tests/test_flow16.py)，覆盖 3× 快转、变更分辨率、RGB/RGBA 对齐、硬切、方向一致的中心网格、2× 与 4× 对照等。

## 复测

项目根目录运行，适配器序号按本机调整。画质和网格测试使用探针，时间测试使用 runtime 子目录中的运行版。复测连续素材需本地 runs/v065/shots。

```powershell
$out = '..\.test-tmp\frayxel-dev16-repro'
python -m experiments.flow15.build $out base reuse --runtime
python -m experiments.flow16.build $out --runtime --names grid guard
python -m experiments.flow16.check $out --adapter 1
python -m experiments.flow16.check $out --adapter 0 --names base grid guard
python -m experiments.flow15.evaluate $out --width 1920 --names base grid
python -m experiments.flow15.evaluate $out --width 1920 --sweep --names base grid
python -m experiments.flow15.evaluate $out --width 1920 --rapid-sweep --names base grid
python -m experiments.flow15.evaluate $out --shots runs/v065/shots --names base grid
$rt = Join-Path $out runtime
Copy-Item "$rt/base/frayxel_gpu.dll" "$rt/base.dll"
Copy-Item "$rt/grid/frayxel_gpu.dll" "$rt/grid.dll"
Copy-Item "$out/grid.hlsl" "$rt/grid.hlsl"
python -m experiments.flow15.bench $rt --adapter 1 --candidate grid --rapid --rounds 48
python -m experiments.flow15.bench $rt --adapter 0 --candidate grid --rapid --rounds 48
$env:FRAYXEL_FLOW16 = (Resolve-Path $out).Path
python -m unittest tests.test_flow16
```
