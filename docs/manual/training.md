# 训练、校准与续训

[返回手册](../reference.md) · [接入指南](../integration.md)

## 在新电脑上安装训练与评测工具

建议使用 64 位 Python 3.12。Windows PowerShell 下执行以下命令。

~~~powershell
git clone https://github.com/shiquc/Frayxel-Frame-Generation.git
cd Frayxel-Frame-Generation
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

GPU 训练模式通过 `fxSamples` 取回与推理共用的候选颜色和特征，每组三帧最多抽取 2048 个位置。Python / NumPy 在 CPU 上计算损失、反向传播并用 Adam 更新融合网络。光流算法固定。两个后端共用推理权重格式，续训必须沿用原检查点的光流后端。

训练可选 `--squared-weight` 和 `--flow-weight`，两者默认均为 0，需为非负有限值。前者给 Charbonnier 损失加上 RGB 均方误差，后者只在融合比两路运动补偿色的等权均值更差时追加两者的均方误差差值。这个训练参考保持不变，与第 38 轮起的 GPU 纯光流整帧输出有区别。先对单个像素的三个颜色通道求均值，再取正值。续训时自动继承检查点的权重系数，旧检查点缺失的系数按 0 处理。更换系数请另建训练目录。

~~~powershell
python -m frayxel train data/demo/train --backend d3d11 --out runs/flow-loss --epochs 8 --seed 42 --squared-weight 3 --flow-weight 1
~~~

`--pair-weight` 可选，默认 0，必须是非负有限值。此项只在训练时使用真实中间帧。把目标 RGB 投影到两路光流颜色构成的线段，投影比例作为相对评分的软标签。颜色越接近，监督越弱。任一路被屏蔽时不计此项。它不直接约束原图均值的份额，原有整帧颜色损失仍然生效。续训自动继承该系数，缺少此字段的旧检查点按 0 处理。启用时请使用支持此选项的版本续训。

~~~powershell
python -m frayxel train data/sequences/train --backend d3d11 --init-model frayxel/motion.json --learning-rate 0.00025 --squared-weight 1 --pair-weight 0.25 --epochs 2 --out runs/pair
~~~

已有 `model.json` 可直接推理。当前 D3D11 训练标识为 `d3d11-block-v5-ring24px`。旧版 GPU 检查点需在对应版本续训。第十七至十九轮 `d3d11-block-v5-ring12` 使用提交 `8bbbe8e`，第十六轮 `d3d11-block-v5-wide7` 使用提交 `6843ecc`，第十二至十五轮 `d3d11-block-v5-axial4` 使用提交 `d74a387`，第十一轮 `d3d11-block-v5-axial` 使用提交 `7af1b92`，第十轮 `d3d11-block-v5-foreground` 使用提交 `555a817`，第九轮 `d3d11-block-v5-footprint` 使用提交 `01e6cce`，第七、八轮 `d3d11-block-v5-reach` 使用提交 `a1a401a`，第六轮 `d3d11-block-v5-adaptive` 使用提交 `a884edf`，第五轮 `d3d11-block-v5-trajectory` 使用提交 `ae76f29`，第三、四轮 `d3d11-block-v5-neighbors` 使用提交 `0497609`，第二轮 `d3d11-block-v5-cross` 使用提交 `fa104ed`，首轮 `d3d11-block-v5-grid9` 使用 `ec0d04e`，`d3d11-block-v4` 使用 v0.4.0，`d3d11-block-v3` 使用开发版 `a4d4692`。升级后训练请另建目录。CPU 检查点不受影响。

### 微调已有模型

用 `--init-model` 指定同结构的推理 JSON，训练从第 1 轮开始，重新初始化 Adam 状态，并按当前后端提取样本。可用 `--learning-rate` 指定正数学习率，默认值为 0.005。下面的例子以默认 GPU 模型为起点，用较小的学习率训练两轮，随后从检查点续训到第四轮。

~~~powershell
$run = "../.test-tmp/finetune"
python -m frayxel train data/demo/train --backend d3d11 --init-model frayxel/motion.json --learning-rate 0.0001 --epochs 2 --seed 42 --out $run
python -m frayxel train data/demo/train --backend d3d11 --resume --epochs 4 --out $run
~~~

新训练目录会记录初始 JSON 的 SHA-256 和学习率。续训使用检查点保存的权重、Adam 状态与学习率，无需原始 JSON。不能同时传入 `--resume` 和 `--init-model`，续训时也不能改学习率。旧检查点缺少学习率字段时按 0.005 处理，原有后端和数据指纹校验仍生效。

### 可选的空间差分训练

`--spatial-weight` 控制相邻像素 RGB 差分损失，默认 0，须为非负有限值。启用后，训练器在同一张参考中间帧中抽取水平和垂直相邻的像素对，额外采样高对比边界。模型学习还原两端的真实颜色差，能同时惩罚模糊和虚假的边缘。该项可与运动、双向评分及时序损失一起使用。只需要原有训练三帧，不需要额外的连续镜头。

~~~powershell
python -m frayxel train data/sequences/train --backend d3d11 --init-model frayxel/motion.json --learning-rate 0.00025 --squared-weight 2 --spatial-weight 0.1 --epochs 3 --out ../.test-tmp/spatial
~~~

训练时会再遍历一次主训练集提取像素对，核对内容指纹并缓存样本。推理不增加采样或网络参数。续训自动沿用原系数，旧检查点没有此字段时按 0 处理。使用了空间差分的检查点请用支持该参数的版本续训。[第二十七轮](../benchmarks/v0.5/BENCHMARK-v0.5-dev27.md)记录了与普通微调的对照，当前默认模型保持不变。

### 可选的时序训练

`--temporal-dir` 指向获准训练的连续镜头，`--temporal-weight` 为正数时启用。训练比较相邻生成帧在同一屏幕位置的预测误差变化。目标画面自身的运动会从差值中扣除。推理仍然只读取 A、B。省略这两个选项时沿用原训练方式。

使用 `python -m frayxel.sequences prepare` 生成的训练目录，或按 `游戏/镜头/00001/{a,mid,b}.png` 组织。每个镜头独立成目录，按原始帧号补零排序。同一镜头内编号相差 2 的中间帧才会配对，前组 B 必须与后组 A 逐像素相同。间隔大于 2 时跳过该处，不跨镜头计算。每个连续镜头至少需要五张原始帧才能形成一对。主训练目录与时序目录可以相同。不要使用验证集或测试集训练。

~~~powershell
python -m frayxel train data/demo/train --backend d3d11 --out runs/temporal --epochs 8 --seed 42 --squared-weight 3 --flow-weight 1 --temporal-dir data/sequences/train --temporal-weight 0.3
python -m frayxel train data/demo/train --backend d3d11 --out runs/temporal --epochs 12 --resume --temporal-dir data/sequences/train
~~~

续训时须再次提供同一时序数据集，损失系数由检查点继承。主数据与时序数据分别校验内容指纹。使用支持时序损失的版本续训这类检查点。

### 复现 GPU 默认权重（在 v0.4.0 标签下执行）

默认的 `motion.json` 仍来自 v0.4.0。在 main 上运行同一命令会使用新版光流重新训练，得到不同权重。

以下命令从零生成 144 组 640×360 的分层运动场景，包含镜头平移、旋转、缩放、不同速度的前景、细杆和固定文字。训练共采样 294,912 个位置，使用 16 轮优化。验证时另用未参与训练的镜头。不同 GPU、驱动和数值库可能造成权重差异。

~~~powershell
python -m frayxel.motion data/motion-train --count 144 --seed 42
python -m frayxel train data/motion-train --backend d3d11 --out runs/motion --epochs 16 --seed 42
python -m frayxel evaluate data/demo/val --backend d3d11 --model runs/motion/model.json --csv runs/motion/demo.csv
~~~

评测 CSV 的 `gpu_flow_ms` 含亮度金字塔和双向搜索，`gpu_fusion_ms` 包含重投影和像素融合。两者均使用 GPU 时间戳，时间戳无效时留空。`wall_ms` 还包含 Python 调用、通道转换、上传、同步和读回。文件解码、着色器编译、游戏渲染与显示等待均在计时范围以外。

评测还会从真实中间帧提取灰度 Canny 边缘（阈值 60、140），用 5×5 方形核扩展 2 像素。`edge_pixels` 表示覆盖像素数，`frayxel_edge_mae` 是覆盖区内 RGB 各通道的平均绝对误差，取值 0 到 255，越低越好。无边缘时该项留空。汇总按实际覆盖像素数加权。该指标包含轮廓和纹理，不能单独判断遮挡。参考帧只参与评测。

## 用自己的画面

~~~shell
python -m frayxel interpolate A.png B.png outputs/mid.png
python -m frayxel interpolate A.png B.png outputs/flow.png --flow-only
~~~

输入需同尺寸，8 位 RGB 或 RGBA，长宽分别为 32 到 16384 像素。读取 RGBA 时会丢弃透明通道。输出为 RGB PNG。选择同一镜头、连续时间的画面，跨镜头请跳过插帧。CPU 和无参数的 `load_model()` 使用 `frayxel/starter.json`。EXE、D3D11 命令行及 `D3D11.interpolate` 默认使用 `frayxel/motion.json`。显式传入权重时以传入文件为准。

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

[v0.5 第四轮融合对照](../benchmarks/v0.5/BENCHMARK-v0.5-dev4.md)记录了评分缩放实验。默认权重沿用 v0.4.0。可单独导出实验权重并检查相对纯光流的逐帧收益。

~~~powershell
$work = Join-Path (Resolve-Path ..) ".test-tmp/fusion-review"
python -m frayxel scale-model frayxel/motion.json "$work/soft.json" --scale 0.75
python -m frayxel evaluate data/demo/val --backend d3d11 --model "$work/soft.json" --csv "$work/scores.csv" --maps "$work/maps"
~~~

模型输出文件和图像目录需使用新路径。CSV 中 `fusion_gain_db` 为融合相对纯光流的 PSNR 差值，`fusion_vs_flow` 根据未舍入的结果判断胜负。`fusion_excess_mse` 为相对纯光流逐像素超出的 RGB 均方误差，改善的像素记 0，按全部像素平均，单位为 8 位色阶的平方。训练使用归一化颜色，评测使用量化后的输出。可选的 `--maps` 在每组相对目录保存 `fusion.png`。青绿色表示融合的逐像素 RGB 平均绝对误差更低，橙色表示纯光流更低。差值达到 12 色阶时颜色饱和。图像使用绝对误差，PSNR 使用平方误差，两者可能给出不同的排序。

~~~shell
python -m frayxel evaluate data/demo/val --csv runs/starter.csv
python -m frayxel train data/demo/train --out runs/demo --epochs 12 --seed 42
python -m frayxel evaluate data/demo/val --model runs/demo/model.json --csv runs/demo/val.csv
python -m frayxel interpolate A.png B.png outputs/custom.png --model runs/demo/model.json
python -m unittest discover -s tests -v
~~~

`demo` 默认创建 100 组 256×144 画面，80 组训练、20 组验证，固定种子 42。起始权重采用上述训练命令生成。对比指标包括原图均值、光流对齐后等权混合、学习式融合的 RGB PSNR。汇总值按全部像素的均方误差计算。计时为单对图片的 CPU 推理耗时，含光流与合成，排除读写、加载权重和显示。不同平台的 OpenCV、浮点优化和线程调度可能带来差异。

### 校准融合权重

`scale-model` 可同时调整位移输入和融合评分，输出为独立推理模型。例如复测第十八轮候选时使用以下参数。

~~~powershell
python -m frayxel scale-model frayxel/motion.json ../.test-tmp/calibrated.json --scale 1 --motion-scale 1.3 --score-bias -0.25
~~~

`--motion-scale` 默认为 1，乘到第一层对应位移长度的权重行。它作用于已归一化、截断的位移特征，不改变光流本身。`--scale` 先乘到两路有效评分，随后加上 `--score-bias`（默认 0）。负偏置会提高原始两帧均值在融合中的权重。被屏蔽的候选依然无效。校准在导出时完成，无需修改 GPU 着色器或重新训练。导出的 JSON 保留来源文件的 SHA-256 和本次参数。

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
