# 第 49 轮 · 预训练教师与输出蒸馏

[评测报告](../../docs/benchmarks/BENCHMARK-v0.5-dev49.md)包含完整对照。仅用于离线检查，未改动第 42 轮运行版。原版 D3D11 负责生成基线。学生在 CPU 上修正基线，推理不需要 RIFE。双路混合另需真实的教师输出。

## 实验包运行

在解压根目录使用 Windows x64 和 Python 3.12。安装 `requirements.txt` 后可运行双路混合。学生推理与训练还需要 PyTorch。

```powershell
python -m pip install -r requirements.txt
python -m experiments.teacher49.hybrid models/hybrid.npz a.png b.png teacher.png mixed.png
python -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
python -m experiments.teacher49.student models/distill.pt a.png b.png out.png
python -m unittest discover -s tests -p test_teacher49.py
```

输入为等大 RGB 8 位图像。teacher.png 是外部模型根据 a.png 和 b.png 得到的时间中点，不能用真实中点替代。实验包提供第 42 轮 DLL。使用仓库源码时自行构建 Release 或指定 `FRAYXEL_DLL`。请确认该环境变量没有指向其他实验 DLL。

|权重|学习内容|推理需要教师输出|
|---|---|---|
|direct.pt|真实中点|否|
|distill.pt|RIFE 预测的中点|否|
|selective.pt|真实中点及局部更准的教师结果|否|
|hybrid.npz|两路输出混合权重|是|

## 复训

准备有训练权限的四个分区 games、maze、maze120、synthetic。每个样本目录存放 a.png、mid.png、b.png 和 teacher.png，最短边至少 64。评测录像和保留镜头不得放进训练目录。缓存按 A、B、第 42 轮输出、真实中点、教师输出的顺序保存。用新的输出目录运行。

```powershell
python -m experiments.teacher49.prepare train-root cache
python -m experiments.teacher49.train cache new-models
python -m experiments.teacher49.fit_hybrid cache new-models/hybrid.npz
```

本机实验从第 47 轮原图缓存生成相同排列的训练文件，教师通过独立的 VapourSynth / ncnn Vulkan 进程离线生成。第三方运行时、模型、训练数据和录像不随包分发。[tiles.py](tiles.py) 提供分块接口，predict 接受两张 H×W×3 uint8 RGB 图像并返回等大 RGB 中点。建议先用本地已有模型核对色彩、时间位置和填充规则。
