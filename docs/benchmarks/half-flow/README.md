# v0.7.0-dev12 · 半分辨率光流搜索与运动边界

**下一步优先查粗层运动丢失。** 末层亚像素修正对体素旋转和赛车有小幅帮助，但对边界大错改善有限，林地的时序误差还会增加。六种变体均保留为独立实验。默认运行路径沿用 [dev6](../static/README.md)，不增加宿主输入、历史纹理或网络推理。

## 最值得查的错误

[运动跳变统计](../../../experiments/flow12/inspect_grid.py)使用基线的双向光流。水平或垂直相邻格子中，任一方向的向量相差至少 8 个原图像素，就把两格覆盖的 8×8 区块标出。三个中间时刻和所有变体使用同一张固定掩码。这个选区用于定位问题，不能当作真实物体轮廓。

T600 上 15 段镜头各取首、中、尾三个窗口。跳变区占总面积 **31.32%**，贡献 **59.09%** 的 RGB 平方误差。去掉合成公路后分别为 24.75% 和 54.64%。体素旋转为 14.51% 和 31.32%，林地为 41.28% 和 60.50%。亚像素修正在全部跳变区仅提升 0.0019 dB。

[合成验证](../../../experiments/flow12/motion.py)另用 16 组 960×540 旋转平移背景、宽前景和细竖条，种子 27000–27015。双向统计单一来源图层、目标中心仍可见的网格，排除目标靠近画面外缘的点。用图层边缘附近的格子和其余格子分别计算平均端点误差（EPE，原图像素）。T600 上，亚像素修正使内部误差由 1.410 降至 1.316，边缘只从 9.456 降到 9.411。

[父网格诊断](../../../experiments/flow12/parents.py)进一步检查基线中 EPE 超过 8 像素的边缘点。直接读取上一层原始运动，按与真值的距离是否在 3 像素内统计。每张卡共 13,752 个有效边缘点。

| GPU | 错超 8 px | 所在父格命中 | 只有相邻父格命中 | 3×3 内均未命中 |
| --- | ---: | ---: | ---: | ---: |
| NVIDIA T600 Laptop | 2,547 | 109 | 302 | 2,136（83.86%） |
| AMD Radeon 核显 | 2,566 | 114 | 320 | 2,132（83.09%） |

该诊断只看已有的原始向量，未模拟插值、额外搜索或遮挡重建。比例不能直接外推到游戏录像。下一轮沿金字塔回溯，区分正确位移未被搜索和搜索过却被邻近背景淘汰。若粗层修正开销偏大，再检查遮挡区双向一致性。

## D3D11 性能版 4× 画质

[构建工具](../../../experiments/flow12/build.py)在临时副本里替换性能版半分辨率光流的最后一次稀疏搜索，仅在该层长边大于 400 且存在更粗层时生效。保持合成不变。下表为 T600 的 45 个窗口。ΔPSNR 按所有生成帧 RGB 平方误差合计计算，正值更好。运动边缘时序 MAE 包含原帧交界的残差变化，越低越好。

| 变体 | 改动 | ΔPSNR（dB） | 边缘时序 MAE | 改善 / 下降 / 持平 |
| --- | --- | ---: | ---: | ---: |
| base | dev6 | 0 | 16.60580 | 0 / 0 / 45 |
| near | 匹配较好时缩短邻域跨度，直接取网格中心运动 | +0.00005 | 16.59966 | 8 / 19 / 18 |
| compact | 13 个亮度样本间距从 1.85 改为 1.25 | −0.14744 | 16.87390 | 6 / 21 / 18 |
| fraction | 非零中心胜出时，复用四个轴向代价做抛物线拟合，每轴最多移动半个该层像素 | +0.00649 | 16.61575 | 25 / 2 / 18 |
| stable | 按中心代价及其相对优势衰减亚像素修正 | +0.00288 | 16.61424 | 26 / 1 / 18 |
| cross | 在 stable 上去掉四个局部对角候选 | −0.00912 | 16.69254 | 1 / 26 / 18 |
| reuse | 双向匹配共用每线程 13 个中心样本 | 0 | 16.60580 | 0 / 0 / 45 |

AMD 核显快测中 fraction 提升 0.00669 dB，25 个窗口改善、2 个下降、18 个持平。两张卡的 reuse 在各自 45 个窗口均未改变任何末层向量。小尺寸镜头不触发本轮改动。

T600 连续测试覆盖 289 批、867 张生成帧。逐批核对基线的平方误差、边缘绝对误差及像素数，与 dev6 存档一致。

| 变体 | ΔPSNR（dB） | 边缘时序 MAE | 改善 / 下降 / 持平 |
| --- | ---: | ---: | ---: |
| base | 0 | 16.36537 | 0 / 0 / 289 |
| fraction | +0.00747 | 16.37681 | 149 / 3 / 137 |
| stable | +0.00311 | 16.37438 | 146 / 6 / 137 |
| cross | −0.01071 | 16.45086 | 13 / 139 / 137 |

fraction 在体素和赛车分别提升 0.03104 和 0.01403 dB。林地只提升 0.00273 dB，边缘时序 MAE 增加 0.06686。合成公路的时序 MAE 降低 0.01433。暂不默认启用。

## 1080p GPU 时间

Windows x64 Release。四对固定 RGBA8 输入（赛车、林地、体素、山寺），预热 6 轮后交替运行。按每批光流加合成时间的中位数，计算相对同组基线的变化。以下是四个场景的范围，负值表示更快。cross 来自 24 轮测试，reuse 与 fraction 取同一组 36 轮复测。

| 变体 | T600 2× | T600 4× | AMD 2× | AMD 4× |
| --- | ---: | ---: | ---: | ---: |
| cross | −6.78% 至 −4.91% | −3.70% 至 −2.97% | −1.98% 至 −0.35% | −0.33% 至 +1.77% |
| reuse | +0.56% 至 +0.90% | +0.31% 至 +0.55% | −0.32% 至 +1.15% | −0.16% 至 +2.58% |
| fraction | −0.93% 至 +0.12% | −0.35% 至 +0.25% | −0.47% 至 +0.39% | −0.32% 至 +1.16% |

AMD 4× 的 fraction 在另一组 24 轮测试中增加 2.52%–3.22%，耗时有波动。保留对角候选，停止尝试手动缓存中心样本。未测 D3D12、Vulkan、宿主呈现和端到端延迟，AMD 未跑完整连续集。

## 复测

使用 Windows x64、VS C++、CMake、Windows SDK 和项目 Python 依赖。适配器编号按本机调整。合成验证和 [dev12 测试](../../../tests/test_flow12.py)不需要录像。测试覆盖 931×511、640×360、2×/3×/4×、标准版隔离、静止、时间反转（允许 1 级舍入误差）、RGB 与 RGBA 对照。

~~~powershell
$work = Join-Path (Resolve-Path ..) '.test-tmp/frayxel-dev12'
python -m experiments.flow12.build $work base near compact fraction stable cross reuse
$env:FRAYXEL_FLOW12 = $work
foreach ($index in 1,0) {
    $env:FRAYXEL_TEST_ADAPTER = "$index"
    python -m unittest tests.test_flow12
    python -m experiments.flow12.motion $work --adapter $index
    python -m experiments.flow12.parents $work --adapter $index
}
~~~

录像和计时输入需另备。每个计时文件包含两帧连续紧密排列的 1920×1080 RGBA8 图像，将路径数组放入 `$pairs`。以下示例用适配器 1，快测和计时可切换至适配器 0。

~~~powershell
python -m experiments.flow12.inspect_grid $work runs/v065/shots --adapter 1 --names base near compact fraction
python -m experiments.flow12.inspect_grid $work runs/v065/shots --adapter 1 --names base stable cross
python -m experiments.flow12.inspect_grid $work runs/v065/shots --adapter 1 --names base reuse
python -m experiments.side11.evaluate $work runs/v065/shots --adapter 1 --mode sequence --by-phase --names base fraction stable cross
python -m experiments.side11.bench $work @pairs --adapter 1 --names base near compact fraction
python -m experiments.side11.bench $work @pairs --adapter 1 --names base fraction stable cross
python -m experiments.side11.bench $work @pairs --adapter 1 --rounds 36 --names base reuse fraction
~~~
