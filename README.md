# Frayxel Frame Generation

**v0.1.0 · 纯画面 2× 插帧 · CPU 参考实现**

给定连续的两张 SDR 画面 A、B，生成时间点 t = 0.5 的中间画面。按 A → 中间帧 → B 播放。运行时只读取图像。项目包含光流估计、可训练的像素融合网络、起始权重、合成数据生成器和评测工具。

本版用于离线算法验证。实时游戏接入、GPU 计算和多倍帧调度属于后续工作。

## 在新电脑上运行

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

1. OpenCV DIS Fast 从两张画面估计正向和反向光流。
2. 在目标时间反向查找两个源像素，做两次位置迭代，计算颜色差、双向一致性、重投影误差、位移及越界情况。
3. 两个方向共享同一个 8 → 12 → 1 的微型网络，共 121 个可训练参数。每一侧的分数和原图平均候选的固定分数共同经过 softmax，越界的源像素被屏蔽。
4. 用三组权重混合两个运动补偿结果和原图均值。损失为 Charbonnier，优化器为 Adam。推理按 64 行分块，光流保留整帧。

当前网络只能为候选像素分配权重。光流丢失的细线、两端都不可见的区域、快速遮挡和半透明粒子仍可能出现重影或局部拉伸。固定 HUD 目前也依靠融合层处理。

## 开发顺序

先用独立的游戏验证集比较光流与融合层，记录画质、帧时间和失败样本。之后将光流与融合分开计时，移植 GPU 计算，逐阶段对齐 CPU 输出。最后加入多时间点训练、共享运动估计和游戏呈现调度。
