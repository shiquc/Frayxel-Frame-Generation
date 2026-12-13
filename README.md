# Frayxel Frame Generation

**v0.2.0 · 纯画面 2× 插帧 · Windows C++ / D3D11 / HLSL 与 Python CPU 参考版**

给定连续的两张 SDR 画面 A、B，生成时间点 t = 0.5 的中间画面。按 A → 中间帧 → B 播放。运行时只读取图像。项目包含光流估计、可训练的像素融合网络、起始权重、合成数据生成器和评测工具。

可通过独立 EXE 或 DLL 在 GPU 上完成光流估计和神经网络融合。当前接口每次上传两张画面，读回一张中间帧，适合离线验证。游戏纹理直连、实时呈现调度和多倍率属于后续工作。

## Windows 原生运行

在仓库根目录操作。需要 64 位 Windows、D3D11 功能级别 11.0 的显卡、CMake 3.20+、Visual Studio C++ 桌面开发工具及含 C++/WinRT 的 Windows SDK。

~~~powershell
cmake -S . -B build -A x64
cmake --build build --config Release
.\build\Release\frayxel.exe A.png B.png outputs\mid.png
.\build\Release\frayxel.exe A.png B.png outputs\custom.png runs\gpu\model.json
~~~

前三条命令可直接使用已有的 8 位 SDR 图片。最后一条使用自训模型。独立运行时将 `frayxel.exe`、`frayxel_gpu.dll`、`midpoint.hlsl` 和 `starter.json` 放在同一目录，目标电脑需要 x64 Visual C++ 运行库。修改着色器或默认权重后重新构建即可同步到输出目录。程序启动时编译着色器，默认选择独立显存最多的硬件适配器。

C++ 调用接口见 [native/frayxel.h](native/frayxel.h)。每个工作线程创建一个上下文，顺序复用，结束时调用 `fxDestroy`。传入紧密排列的 RGBA8 内存和 121 个 float 权重，按 `w[8][12]`、`b[12]`、`out[12]`、`bias[1]` 排列。权重指针为空时输出两个运动补偿候选的均值。使用返回码检查失败，并在同一线程读取 `fxLastError()`。

## 在新电脑上安装训练与评测工具

建议使用 64 位 Python 3.12。Windows PowerShell 下执行以下命令，私有仓库需要有读取权限的 GitHub 账号。

~~~powershell
git clone https://github.com/shiquc/Frayxel.git
cd Frayxel
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m frayxel demo data/demo
.\.venv\Scripts\python.exe -m frayxel interpolate data/demo/val/00000/a.png data/demo/val/00000/b.png outputs/mid.png
~~~

打开 `outputs/mid.png`，对照 `data/demo/val/00000/mid.png`。前者由模型生成，后者是独立渲染的参考图。命令会自动创建输出目录。重复生成数据时请使用新目录。

Linux、macOS 可以用 `python3.12 -m venv .venv` 创建环境，执行 `source .venv/bin/activate` 后使用 `python`。以下命令均假设已经激活环境。Windows 可运行 `.\.venv\Scripts\Activate.ps1`，也可以继续使用上面的解释器完整路径。

## 先验证 GPU 推理，再训练

先按上面的步骤构建 C++ 版并创建一次 `data/demo`。Python 默认使用 CPU。指定 `--backend d3d11` 可在训练、评测和插帧时共用 GPU 着色器，额外传入 `--adapter 0` 等 DXGI 序号可选择显卡。自定义构建目录可用环境变量 `FRAYXEL_DLL` 指向 DLL 的完整路径。

~~~powershell
python -m frayxel interpolate data/demo/val/00000/a.png data/demo/val/00000/b.png outputs/gpu.png --backend d3d11
python -m frayxel evaluate data/demo/val --backend d3d11 --csv runs/gpu-before.csv
python -m frayxel train data/demo/train --backend d3d11 --out runs/gpu --epochs 12
python -m frayxel evaluate data/demo/val --backend d3d11 --model runs/gpu/model.json --csv runs/gpu-after.csv
.\build\Release\frayxel.exe data\demo\val\00000\a.png data\demo\val\00000\b.png outputs\trained.png runs\gpu\model.json
python -m frayxel train data/demo/train --backend d3d11 --out runs/gpu --epochs 24 --resume
python -m unittest discover -s tests -v
~~~

GPU 训练模式通过 `fxSamples` 取回与推理共用的候选颜色和特征，每组三帧最多抽取 2048 个位置。Python / NumPy 在 CPU 上计算损失、反向传播并用 Adam 更新融合网络。光流算法固定。两个后端共用推理权重格式，续训必须沿用原检查点的光流后端。起始权重来自 CPU 版。训练新权重后应在独立游戏镜头上对比，再决定是否替换。

评测 CSV 的 `gpu_flow_ms` 含亮度金字塔和双向搜索，`gpu_fusion_ms` 包含重投影和像素融合。两者均使用 GPU 时间戳，时间戳无效时留空。`wall_ms` 还包含 Python 调用、通道转换、上传、同步和读回。文件解码、着色器编译、游戏渲染与显示等待均在计时范围以外。

## 用自己的画面

~~~shell
python -m frayxel interpolate A.png B.png outputs/mid.png
python -m frayxel interpolate A.png B.png outputs/flow.png --flow-only
~~~

输入需同尺寸，8 位 RGB 或 RGBA，长宽分别为 32 到 16384 像素。读取 RGBA 时会丢弃透明通道。输出为 RGB PNG。选择同一镜头、连续时间的画面，跨镜头请跳过插帧。默认权重位于 `frayxel/starter.json`。

~~~python
from frayxel import interpolate, load_model
from frayxel.data import read_rgb, write_rgb

model = load_model()
a, b = read_rgb("A.png"), read_rgb("B.png")
mid = interpolate(a, b, model)
write_rgb("outputs/mid.png", mid)
~~~

内存接口接收和返回 H×W×3 的 RGB uint8 NumPy 数组。直接调用 OpenCV 读取图片时留意 BGR 通道顺序。

## 训练和对比

~~~shell
python -m frayxel evaluate data/demo/val --csv runs/starter.csv
python -m frayxel train data/demo/train --out runs/demo --epochs 12 --seed 42
python -m frayxel evaluate data/demo/val --model runs/demo/model.json --csv runs/demo/val.csv
python -m frayxel interpolate A.png B.png outputs/custom.png --model runs/demo/model.json
python -m unittest discover -s tests -v
~~~

`demo` 默认创建 100 组 256×144 画面，80 组训练、20 组验证，固定种子 42。起始权重采用上述训练命令生成。对比指标包括原图均值、光流对齐后等权混合、学习式融合的 RGB PSNR。汇总值按全部像素的均方误差计算。计时为单对图片的 CPU 推理耗时，含光流与合成，排除读写、加载权重和显示。不同平台的 OpenCV、浮点优化和线程调度可能带来差异。

### 自备数据

每个目录放一组三帧，文件名固定。顶层目录可以有任意层级，示例如下。

~~~text
data/game/
  train/
    track01/0001/a.png
    track01/0001/mid.png
    track01/0001/b.png
  val/
    track02/0001/a.png
    track02/0001/mid.png
    track02/0001/b.png
~~~

取等时间间隔的三张真实帧，例如 120 FPS 素材中的第 0、1、2 帧。中间帧只作为训练标签和评测参考。先按镜头或关卡划分训练集和验证集，再切成三帧组，避免相邻画面泄漏。建议覆盖快速转向、遮挡、雨雪、细线、字幕和静态准星。去除切镜、掉帧、重复帧和已插帧素材。

训练每组抽取约 1000 个均匀像素，另外抽取至多约 1000 个有明显变化的像素。特征预计算后缓存在内存，训练集很大时先用一个子集验证。当前实现采用 NumPy 在 CPU 上训练融合层，光流部分固定。

### 换电脑续训

- **只推理**时克隆仓库即可使用起始权重。自训模型只需要额外复制 `model.json`。
- **继续训练**时使用相同代码版本，复制同一训练集及 `runs/demo/checkpoint.npz` 到新电脑，保留样本相对目录和文件名。默认合成集也可在新电脑用相同参数重新生成。
- 每个 epoch 结束时原子替换检查点，保存权重、Adam 状态、步数、随机种子和数据指纹。续训从最近完成的 epoch 开始，`--epochs` 表示累计目标轮数，随机种子沿用检查点。数据指纹不匹配时训练会停止。
- `data/`、`runs/` 和 `outputs/` 都已加入 Git 忽略列表。通过自己的文件同步方式传输数据集和训练状态。每台电脑使用独立的实验目录。

~~~shell
python -m frayxel train data/demo/train --out runs/demo --resume --epochs 24
python -m frayxel evaluate data/demo/val --model runs/demo/model.json --csv runs/demo/val-24.csv
~~~

## 算法

1. CPU 使用 OpenCV DIS Fast。D3D11 使用自研 HLSL 分层块匹配，在最多六级亮度金字塔上从粗到细搜索，每个 4×4 块保存一对正反向运动矢量。两种光流实现会得到不同的位移。
2. 在目标时间反向查找两个源像素，做两次位置迭代，计算颜色差、双向一致性、重投影误差、位移及越界情况。
3. 两个方向共享同一个 8 → 12 → 1 的微型网络，共 121 个可训练参数。每一侧的分数和原图平均候选的固定分数共同经过 softmax，越界的源像素被屏蔽。
4. 用三组权重混合两个运动补偿结果和原图均值。损失为 Charbonnier，优化器为 Adam。CPU 推理按 64 行分块，GPU 计算着色器按 8×8 线程组调度。

当前网络只能为候选像素分配权重。光流丢失的细线、两端都不可见的区域、快速遮挡和半透明粒子仍可能出现重影或局部拉伸。固定 HUD 目前也依靠融合层处理。

## 开发顺序

优先改进快速转向与遮挡边缘的运动估计，持续比较固定测试集的画质和耗时。之后接入显存内纹理，再处理多时间点训练、共享运动估计和游戏呈现调度。
