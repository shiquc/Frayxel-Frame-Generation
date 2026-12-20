# Frayxel v0.4.0 的实现与权重来源

本记录对应标签 `v0.4.0`（`d0aa6f8`）。以下路径和提交用于核对代码与训练过程。分层块匹配、双向一致性检查、重投影、softmax、Charbonnier 损失和 Adam 都是已有方法。

## 实现和依赖

| 部分 | 实现位置和来源 |
| --- | --- |
| CPU 光流 | [core.py](frayxel/core.py) 调用 OpenCV 的 `DISOpticalFlow_create`，使用 FAST 预设。OpenCV 还用于图像读写、重采样、合成数据和评测。 |
| GPU 光流和合成 | [midpoint.hlsl](frayxel/midpoint.hlsl) 与 [gpu.cpp](native/gpu.cpp) 在 `a1a18ac` 引入。`8212134` 加入运动先验与白色笔画保护，`a4d4692` 加入轨迹修正，`f69d81b` 加入精细层交错采样。 |
| 融合训练 | [model.py](frayxel/model.py) 和 [train.py](frayxel/train.py) 在 `d898c5f` 引入。使用 NumPy 完成前向计算、梯度计算和参数更新。GPU 训练通过 `fxSamples` 提取特征及候选颜色。 |
| Windows 运行时 | [CMakeLists.txt](CMakeLists.txt) 列出链接库。原生程序使用 Windows SDK、D3D11、DXGI、D3DCompiler、WIC 和 C++/WinRT。运行时从 HLSL 编译着色器，独立 EXE 不需要 Python、OpenCV 或其他插帧产品的 DLL。 |

[requirements.txt](requirements.txt) 固定了 [NumPy 2.2.6](https://pypi.org/project/numpy/2.2.6/) 和 [opencv-python-headless 4.12.0.88](https://pypi.org/project/opencv-python-headless/4.12.0.88/)。Python 用户自行安装依赖。若以后随包提供 Python 环境或第三方二进制，应按实际分发的版本核对各组件的许可证和随附声明。

## 默认权重

两份模型都用 `initialize(42)` 初始化，训练命令不带 `--resume`。训练图像由项目脚本生成。公开游戏录像仅用于[评测](docs/benchmarks/v0.4/BENCHMARK-v0.4.md)，没有进入这两份模型的训练集。

| 文件 | 首次提交 | 合成训练集 | 优化 |
| --- | --- | --- | --- |
| [starter.json](frayxel/starter.json) | `d898c5f` | [data.py](frayxel/data.py) 的 100 组中取 80 组训练，256×144 | CPU DIS，12 轮，1,932 步 |
| [motion.json](frayxel/motion.json) | `d0aa6f8` | [motion.py](frayxel/motion.py) 生成 144 组，640×360 | D3D11 block v4，16 轮，4,608 步 |

按 [README](README.md) 安装依赖并构建 Release 后，在仓库根目录执行以下 PowerShell 命令。`$work` 指向新的仓库外实验目录。

~~~powershell
$work = Join-Path (Resolve-Path ..) (".test-tmp/frayxel-repro-" + [guid]::NewGuid())
python -m frayxel demo "$work/demo" --count 100 --seed 42
python -m frayxel train "$work/demo/train" --out "$work/cpu" --epochs 12 --seed 42
python -m frayxel.motion "$work/motion" --count 144 --seed 42
python -m frayxel train "$work/motion" --backend d3d11 --out "$work/gpu" --epochs 16 --seed 42
~~~

先比较模型 JSON 中的 `metadata.dataset_sha256`。训练器按顺序对每组相对目录名、图像形状和 A、中间帧、B 的 RGB 字节计算摘要。再比较 `weights` 的四组参数。旧版 CPU JSON 缺少后来添加的 `backend` 字段。即使数据指纹相同，浮点运算差异也可能导致权重文件的摘要不同。

2026-12-13 在 T600 Laptop GPU、Python 3.12.10 和上述依赖版本上重新训练，两组数据指纹均与发布模型一致。GPU 模型文件逐字节一致。CPU 模型的 121 个参数最大绝对差约为 0.00000173。在 20 组合成验证图像的 2,211,840 个 RGB 通道值中，有 8 个相差 1。发布的两份模型均与各自留存训练检查点中的参数完全一致。

## 后续引入材料时

- 引用外部代码、着色器或权重时，在对应提交中记录上游地址、版本、许可依据、修改范围和需要保留的声明。来源或授权不清的实现不进入项目。
- 训练前记录素材来源、训练授权范围和按游戏及镜头划分的集合。保留原始授权记录、数据指纹、训练命令和检查点。评测专用素材不参与训练，已用于调参的镜头不再作为独立验收集。
- 发布前核对实际打包清单。录像、实验权重、第三方对照程序和临时日志留在仓库外。
